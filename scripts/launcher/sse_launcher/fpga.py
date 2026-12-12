"""Reactor simulado: encender, apagar y consultar la FPGA simulada.

Solo en perfiles con `simulated_fpga` (hoy, desarrollo). Ver
docs/decisions/0009-lanzador-del-sse.md, seccion Reactor simulado.

- **Encender y apagar usan `scripts/mqtt/fpga.py` tal cual**, dentro del
  contenedor `backend` (importa `app` y `aiomqtt`). Despues de publicar, se
  espera a que el backend abra o cierre la operacion, con `fpga.py status`:
  asi el panel de progreso dice si de verdad paso, y "Apagar y bajar" no
  baja el SSE con la operacion todavia abierta (al volver a levantar, el
  backend la cerraria con la hora de ese momento).
- **El estado se lee del broker**, con `mosquitto_sub` dentro del contenedor
  `mqtt`: es el mensaje SERMO retenido. No se usa `fpga.py status` porque
  tambien consulta la base y es mas lento, y el estado se refresca cada 5 s.

El SSE no controla el reactor: solo lo observa. Esto reemplaza a la FPGA,
que es la que avisa que el reactor arranco o se detuvo (ADR 0004).
"""

from __future__ import annotations

import enum
import json
import re
import shlex
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .commands import REPO_ROOT, CommandResult, Runner
from .profiles import Profile, read_env_file
from .stack import (
    ErrorKind,
    Outcome,
    Output,
    Progress,
    Stack,
    StackError,
    Step,
    run_steps,
    stream_command,
)

# --- Configuracion -----------------------------------------------------------

FPGA_SCRIPT = "/scripts/mqtt/fpga.py"
"""fpga.py dentro del contenedor backend (./scripts se monta en /scripts)."""

BACKEND_ENV = "apps/backend/.env"
BACKEND_ENV_EXAMPLE = "apps/backend/.env.example"
TOPIC_VAR = "MQTT_TOPIC_SERMO"
DEFAULT_TOPIC = "ra0/sermo"

READ_TIMEOUT = 15.0
RETAINED_WAIT = 2
"""Segundos que mosquitto_sub espera el retenido. El broker lo entrega apenas
se suscribe: si no llega en ese tiempo, no hay."""
NO_MESSAGE = 27
"""Codigo de salida de mosquitto_sub cuando se cumple -W sin mensajes."""

PUBLISH_TIMEOUT = 60.0
STATUS_TIMEOUT = 30.0
WAIT_TIMEOUT = 30.0
"""Lo que se espera a que el backend abra o cierre la operacion."""
WAIT_POLL = 1.0

# Lo que imprime `fpga.py status` sobre la base. Si cambia el texto alla, hay
# que cambiarlo aca (lo controla un test).
DATABASE_HEADER = "--- Estado en la base"
OPEN_MARK = "Operacion abierta:"
CLOSED_MARK = "Sin operacion abierta."

# Caracteres de control (C0 salvo salto de linea y tabulador, DEL y C1). El
# mensaje retenido lo puede publicar cualquiera que llegue al broker: en una
# terminal, una secuencia de escape cambiaria lo que se ve.
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def printable(text: str) -> str:
    """El texto sin caracteres de control, para mostrarlo sin riesgo."""
    return _CONTROL_CHARS.sub("\ufffd", text)


def backend_env(root: Path = REPO_ROOT) -> dict[str, str]:
    """Las variables de apps/backend/.env o, en un clon recien hecho, de su
    ejemplo."""
    for name in (BACKEND_ENV, BACKEND_ENV_EXAMPLE):
        path = root / name
        if path.is_file():
            return read_env_file(path)
    return {}


def sermo_topic(root: Path = REPO_ROOT) -> str:
    """El topico SERMO del backend: MQTT_TOPIC_SERMO, o el default del backend."""
    return backend_env(root).get(TOPIC_VAR, "").strip() or DEFAULT_TOPIC


def backend_listens(root: Path = REPO_ROOT) -> bool:
    """False si MQTT_ENABLED apaga la ingesta: el backend no recibe la señal y
    nunca abre ni cierra una operacion."""
    value = backend_env(root).get("MQTT_ENABLED", "").strip().lower()
    return value not in {"0", "off", "f", "false", "n", "no"}


# --- Comandos ----------------------------------------------------------------


def read_command(profile: Profile, root: Path = REPO_ROOT) -> list[str]:
    """Lee el mensaje SERMO retenido, sin esperar mensajes nuevos."""
    return profile.compose_command(
        "exec",
        "-T",
        "mqtt",
        "mosquitto_sub",
        "-h",
        "localhost",
        "-t",
        sermo_topic(root),
        "-C",
        "1",
        "-W",
        str(RETAINED_WAIT),
        "--retained-only",
        root=root,
    )


def fpga_command(profile: Profile, *args: str, root: Path = REPO_ROOT) -> list[str]:
    """`fpga.py` con sus argumentos, dentro del contenedor backend."""
    return profile.compose_command(
        "exec", "-T", "backend", "python", FPGA_SCRIPT, *args, root=root
    )


# Lo que guarda el backend de cada uno (METADATA_MAX_LENGTHS en
# app/mqtt/schemas.py). Mandar mas no cambia nada, y un texto pegado enorme
# haria fallar al sistema al ejecutar el comando.
NAME_MAX = 200
OPERATOR_MAX = 120


def start_args(name: str = "", operator: str = "") -> list[str]:
    """Argumentos de `fpga.py start`. Vacios, el backend usa sus valores por
    defecto. Van como `--name=valor`: un valor que empieza con "-" no se
    confunde con otra opcion."""
    args = ["start"]
    for option, value, limit in (
        ("--name", name, NAME_MAX),
        ("--operator", operator, OPERATOR_MAX),
    ):
        value = value.strip()[:limit].rstrip()
        if value:
            args.append(f"{option}={value}")
    return args


# --- Estado ------------------------------------------------------------------


class ReactorState(enum.Enum):
    ON = "Encendido"
    OFF = "Apagado"
    NO_SIGNAL = "Sin señal"
    """No hay mensaje retenido: nunca se publico, o se borro."""
    UNKNOWN = "Desconocido"
    """El stack esta abajo, o la señal no se pudo leer o interpretar."""

    @property
    def label(self) -> str:
        return self.value


@dataclass(frozen=True)
class ReactorStatus:
    state: ReactorState
    name: str = ""
    """Nombre del ensayo, si el mensaje de encendido lo trae."""
    operator: str = ""
    detail: str = ""
    """El mensaje retenido o por que no se pudo leer, para el "Ver detalle"."""
    message: str = ""
    """Con Desconocido: por que, en palabras simples."""


# Lo mismo que acepta el backend (app/mqtt/schemas.py, con pydantic): si el
# lanzador entendiera otra cosa, mostraria un estado distinto del que tomo el
# backend. Los casos borde estan probados contra el backend en los tests.
_SHORT_TRUE = {"1", "true", "on", "yes", "sermo", "operacion", "operando"}
_SHORT_FALSE = {"0", "false", "off", "no", "detenido", "parado"}
_JSON_TRUE = {"1", "on", "t", "true", "y", "yes"}
_JSON_FALSE = {"0", "off", "f", "false", "n", "no"}
_NUMBER = re.compile(r"[+-]?\d+(\.\d+)?")
# Lo que acepta pydantic como fecha y hora en texto.
_ISO = re.compile(
    r"(?P<date>\d{4}-\d{2}-\d{2})"
    r"(?:[Tt ](?P<time>\d{2}:\d{2}(?::\d{2})?)(?:[.,](?P<fraction>\d+))?"
    r"(?P<offset>[Zz]|[+-]\d{2}:?\d{2})?)?"
)

MAX_SHOWN = 60
"""Largo maximo del nombre y del operador que se muestran: el retenido puede
traer cualquier cosa, y un texto largo estiraria la ventana."""


class InvalidPayload(ValueError):
    pass


def _json_bool(value: object) -> bool:
    """Como un bool de pydantic: sin recortar espacios."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        text = value.lower()
        if text in _JSON_TRUE:
            return True
        if text in _JSON_FALSE:
            return False
    raise InvalidPayload(f"campo `sermo` inválido: {value!r}")


def _valid_unix(value: float) -> bool:
    """Como pydantic: hasta 2e10 son segundos, y mas, milisegundos."""
    seconds = value if abs(value) <= 2e10 else value / 1000
    try:
        datetime.fromtimestamp(seconds, timezone.utc)
    except (OverflowError, OSError, ValueError):
        return False
    return True


def _valid_timestamp(value: object) -> bool:
    """Como un datetime de pydantic: ISO 8601 (o solo la fecha), o tiempo
    Unix como numero o como texto."""
    if value is None:
        return True
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return _valid_unix(value)
    if not isinstance(value, str):
        return False
    if _NUMBER.fullmatch(value):
        return _valid_unix(float(value))
    match = _ISO.fullmatch(value)
    if match is None:
        return False
    # Python 3.10 no acepta en fromisoformat la Z, el offset sin ":", la coma
    # decimal ni fracciones de segundo que no tengan 3 o 6 digitos. Se pasa a
    # la forma que si acepta, solo para ver si la fecha existe.
    date, time_, fraction, offset = match.group("date", "time", "fraction", "offset")
    text = date
    if time_:
        text += f"T{time_}"
        if fraction:
            text += "." + (fraction + "000000")[:6]
        if offset:
            if offset in "Zz":
                offset = "+00:00"
            elif ":" not in offset:
                offset = f"{offset[:3]}:{offset[3:]}"
            text += offset
    try:
        datetime.fromisoformat(text)
    except ValueError:
        return False
    return True


def _text(value: object) -> str:
    """Un metadato para mostrar: sin caracteres de control, con los espacios
    juntos y recortado. Si no es texto, el backend lo ignora."""
    if not isinstance(value, str):
        return ""
    text = " ".join(printable(value).split())
    return text if len(text) <= MAX_SHOWN else text[: MAX_SHOWN - 1].rstrip() + "…"


def parse_sermo(payload: str) -> ReactorStatus:
    """Interpreta el mensaje retenido. Lanza InvalidPayload si no se entiende.

    Vacio es como el broker borra un retenido: "Sin señal", no "Apagado".
    """
    text = payload.strip()
    if not text:
        return ReactorStatus(ReactorState.NO_SIGNAL)
    detail = f"Mensaje retenido: {printable(text)}"
    # Forma corta antes que JSON: "1" y "0" tambien son JSON, como numeros.
    if text.lower() in _SHORT_TRUE:
        return ReactorStatus(ReactorState.ON, detail=detail)
    if text.lower() in _SHORT_FALSE:
        return ReactorStatus(ReactorState.OFF, detail=detail)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise InvalidPayload(f"mensaje no reconocido: {text!r}") from None
    if not isinstance(data, dict) or "sermo" not in data:
        raise InvalidPayload(f"se esperaba un objeto JSON con `sermo`: {text!r}")
    # Un timestamp o un source invalidos hacen que el backend descarte el
    # mensaje entero (los metadatos de `operation`, en cambio, nunca).
    if not _valid_timestamp(data.get("timestamp")):
        raise InvalidPayload(f"`timestamp` inválido: {data['timestamp']!r}")
    if not isinstance(data.get("source"), (str, type(None))):
        raise InvalidPayload(f"`source` inválido: {data['source']!r}")
    if not _json_bool(data["sermo"]):
        return ReactorStatus(ReactorState.OFF, detail=detail)
    operation = data.get("operation")
    if not isinstance(operation, dict):
        operation = {}
    return ReactorStatus(
        ReactorState.ON,
        name=_text(operation.get("name")),
        operator=_text(operation.get("operator")),
        detail=detail,
    )


STACK_DOWN_MESSAGE = "Se consulta con el SSE levantado."


def unknown(message: str, detail: str = "") -> ReactorStatus:
    return ReactorStatus(ReactorState.UNKNOWN, detail=detail, message=message)


def status_from_result(result: CommandResult) -> ReactorStatus:
    """El estado a partir de lo que devolvio mosquitto_sub."""
    if result.returncode == NO_MESSAGE:
        return ReactorStatus(
            ReactorState.NO_SIGNAL,
            detail=printable(f"No hay mensaje retenido.\n\n{result.detail()}"),
        )
    if not result.ok:
        output = f"{result.stdout}\n{result.stderr}"
        message = (
            STACK_DOWN_MESSAGE
            if "is not running" in output
            else "No se pudo leer la señal del broker. El error está en el detalle."
        )
        return unknown(message, printable(result.detail()))
    try:
        return parse_sermo(result.stdout)
    except InvalidPayload as error:
        return unknown(
            "La señal publicada no se puede interpretar. «Encender reactor» la "
            "reemplaza.",
            printable(f"{error}\n\n{result.detail()}"),
        )


def get_reactor_status(
    profile: Profile, runner: Runner, root: Path = REPO_ROOT
) -> ReactorStatus:
    """Lee el mensaje SERMO retenido. No modifica nada."""
    return status_from_result(runner.run(read_command(profile, root), timeout=READ_TIMEOUT))


# --- Encender y apagar -------------------------------------------------------

PUBLISH_ON = Step("publicar-encendido", "Publicar la señal de encendido")
WAIT_OPEN = Step("esperar-apertura", "Esperar a que se abra la operación")
PUBLISH_OFF = Step("publicar-apagado", "Publicar la señal de apagado")
WAIT_CLOSED = Step("esperar-cierre", "Esperar a que se cierre la operación")

START_STEPS = (PUBLISH_ON, WAIT_OPEN)
STOP_STEPS = (PUBLISH_OFF, WAIT_CLOSED)


def _fpga_error(message: str) -> StackError:
    return StackError(ErrorKind.SIMULATED_FPGA, message)


def publish_error(result: CommandResult) -> StackError:
    output = f"{result.stdout}\n{result.stderr}"
    if "is not running" in output or "no container found" in output.lower():
        return _fpga_error(
            "El servidor (backend) no está funcionando. Levante el SSE y vuelva a "
            "intentar."
        )
    return _fpga_error("No se pudo publicar la señal. Revise el detalle.")


def database_state(output: str) -> str | None:
    """Lo que dice `fpga.py status` de la base: la linea de la operacion
    abierta, CLOSED_MARK, o None si no lo dice (p. ej., la base no responde).

    Solo se mira lo que va despues del encabezado de la base: antes, fpga.py
    imprime el mensaje retenido tal cual, y un retenido que dijera "Sin
    operacion abierta." haria bajar el SSE con la operacion abierta.
    """
    _, header, database = output.partition(DATABASE_HEADER)
    if not header:
        return None
    for line in database.splitlines()[1:]:
        line = line.strip()
        if line.startswith(OPEN_MARK) or line == CLOSED_MARK:
            return line
    return None


def _operation_name(line: str) -> str:
    """"Operacion abierta: <id> - <nombre>" -> "<nombre>"."""
    _, _, rest = line.partition(OPEN_MARK)
    _, separator, name = rest.partition(" - ")
    return name.strip() if separator else ""


class SimulatedReactor:
    """Enciende y apaga el reactor simulado de un perfil."""

    def __init__(
        self,
        profile: Profile,
        runner: Runner,
        *,
        root: Path = REPO_ROOT,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        wait_timeout: float = WAIT_TIMEOUT,
        wait_poll: float = WAIT_POLL,
    ) -> None:
        if not profile.simulated_fpga:
            raise ValueError(f"el perfil {profile.key} no tiene reactor simulado")
        self.profile = profile
        self.runner = runner
        self.root = root
        self.sleep = sleep
        self.clock = clock
        self.wait_timeout = wait_timeout
        self.wait_poll = wait_poll

    @property
    def url(self) -> str:
        return self.profile.url(self.root)

    @property
    def realtime_url(self) -> str:
        return realtime_url(self.profile, self.root)

    def start(self, progress: Progress, *, name: str = "", operator: str = "") -> Outcome:
        """Publica SERMO encendido y espera a que el backend abra la operacion."""
        return run_steps(
            [
                (PUBLISH_ON, lambda out: self._publish(out, start_args(name, operator))),
                (WAIT_OPEN, self._wait_open),
            ],
            progress,
            self.url,
        )

    def stop(self, progress: Progress) -> Outcome:
        """Publica SERMO apagado y espera a que el backend cierre la operacion."""
        return run_steps(
            [
                (PUBLISH_OFF, lambda out: self._publish(out, ["stop"])),
                (WAIT_CLOSED, self._wait_closed),
            ],
            progress,
            self.url,
        )

    def _publish(self, out: Output, args: Sequence[str]) -> str:
        command = fpga_command(self.profile, *args, root=self.root)
        result = stream_command(self.runner, out, command, PUBLISH_TIMEOUT)
        if not result.ok:
            raise publish_error(result)
        return ""

    def _not_listening(self) -> StackError | None:
        if backend_listens(self.root):
            return None
        return _fpga_error(
            "La señal se publicó, pero el servidor no la escucha: MQTT_ENABLED "
            "está apagado en apps/backend/.env. Póngalo en true y vuelva a "
            "levantar el SSE."
        )

    def _wait_open(self, out: Output) -> str:
        line = self._wait(out, lambda state: state.startswith(OPEN_MARK))
        if line is None:
            raise self._not_listening() or _fpga_error(
                f"El servidor no abrió la operación en {self.wait_timeout:g} s. "
                "Revise el detalle: muestra la señal publicada y el estado de la base."
            )
        name = _text(_operation_name(line))
        return f"Operación abierta: {name}" if name else "Operación abierta."

    def _wait_closed(self, out: Output) -> str:
        if self._wait(out, lambda state: state == CLOSED_MARK) is None:
            raise self._not_listening() or _fpga_error(
                f"El servidor no cerró la operación en {self.wait_timeout:g} s. "
                "Revise el detalle: muestra la señal publicada y el estado de la base."
            )
        return "La operación quedó en Históricos."

    def _wait(self, out: Output, done: Callable[[str], bool]) -> str | None:
        """Consulta `fpga.py status` hasta que la base diga lo esperado.
        Devuelve esa linea, o None si se cumple el tiempo."""
        command = fpga_command(
            self.profile, "status", "--timeout", "1", root=self.root
        )
        out(f"$ {shlex.join(command)}")
        out(f"(se repite cada {self.wait_poll:g} s, hasta {self.wait_timeout:g} s)")
        deadline = self.clock() + self.wait_timeout
        last: CommandResult | None = None
        while True:
            last = self.runner.run(command, timeout=STATUS_TIMEOUT)
            state = database_state(last.stdout)
            if state is not None and done(state):
                out(printable(state))
                return state
            if self.clock() >= deadline:
                for line in printable(last.detail()).splitlines():
                    out(line)
                return None
            self.sleep(self.wait_poll)


def realtime_url(profile: Profile, root: Path = REPO_ROOT) -> str:
    return f"{profile.url(root)}/realtime"


def stop_and_down(reactor: SimulatedReactor, stack: Stack, progress: Progress) -> Outcome:
    """"Apagar y bajar": baja el SSE solo si la operacion se cerro."""
    outcome = reactor.stop(progress)
    if not outcome.ok:
        assert outcome.error is not None
        error = StackError(
            outcome.error.kind,
            f"{outcome.error.message} El SSE no se bajó, para no dejar la operación "
            "abierta. «Bajar» vuelve a ofrecer bajarlo sin apagar.",
        )
        return Outcome(False, outcome.url, error, outcome.step)
    return stack.down(progress)
