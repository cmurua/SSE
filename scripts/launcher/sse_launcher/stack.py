"""Levantar y bajar el stack.

Levantar hace los pasos que hacia `scripts/dev/up.sh` (que ahora delega aca):

    1. Requisitos: los revisa y, si Docker esta apagado, lo arranca.
    2. Configuracion: crea los .env que falten desde su .env.example y agrega
       a los existentes las variables nuevas del ejemplo.
    3. Imagenes: las construye solo si cambio lo que entra en ellas y no
       llega por bind mount (dependencias, Dockerfiles, el mock de CAS), o si
       se pide. Reconstruir de mas recrea los contenedores sin necesidad.
    4. Contenedores: `docker compose up -d`. Antes reinicia los servicios
       marcados unhealthy, y despues recrea los que quedaron andando sin su
       puerto publicado (como los deja Docker al encontrar el puerto ocupado).
    5. node_modules del frontend: lo renueva si quedo viejo (vive en un
       volumen anonimo que sobrevive a la reconstruccion de la imagen).
    6. Espera al backend, aplica las migraciones (el backend no migra solo) y
       espera al frontend.

Es idempotente: con el stack levantado no cambia nada, y con el stack a
medias completa lo que falta.

Bajar es `docker compose down`, sin `-v`, `--volumes` ni `--rmi`: nunca borra
volumenes, imagenes ni datos (ver docs/decisions/0009-lanzador-del-sse.md,
seccion Levantar y bajar).

El avance se informa con eventos (empezo, una linea de salida, termino,
fallo) a una funcion que recibe quien levanta: la linea de comandos los
imprime y la ventana los muestra en su panel de progreso.
"""

from __future__ import annotations

import enum
import hashlib
import os
import re
import shlex
import shutil
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from .commands import REPO_ROOT, TIMED_OUT, CommandResult, Runner
from .profiles import Profile
from .requirements import (
    DOCKER_CHECKS,
    DOCKER_DAEMON,
    ENV_EXAMPLE_FILES,
    GroupState,
    check_requirements,
    docker_group_state,
    start_docker,
)
from .status import Container, http_responds, parse_ps

# Tiempos maximos. Construir por primera vez descarga las imagenes base y las
# dependencias: con una conexion lenta tarda.
BUILD_TIMEOUT = 3600.0
# `up -d` espera a que las dependencias esten sanas antes de arrancar cada
# servicio (el frontend espera al backend, que espera a la base).
UP_TIMEOUT = 600.0
PS_TIMEOUT = 30.0
DOWN_TIMEOUT = 300.0
MIGRATE_TIMEOUT = 600.0
NPM_LS_TIMEOUT = 60.0
# Lo que se espera a que backend y frontend respondan, como up.sh.
WAIT_TIMEOUT = 120.0
WAIT_POLL = 2.0

# Huella de lo que entra en las imagenes y no llega por bind mount. Se guarda
# dentro de .git para que nunca se versione (el mismo archivo que usaba
# up.sh).
STAMP_NAME = "sse-dev-up.stamp"
BUILD_INPUT_FILES = (
    "infra/docker/backend.Dockerfile",
    "infra/docker/frontend.Dockerfile",
    "apps/backend/pyproject.toml",
    "apps/backend/requirements.lock",
    "apps/frontend/package.json",
    "apps/frontend/package-lock.json",
)
BUILD_INPUT_DIRS = ("infra/cas-mock",)

_ENV_KEY = re.compile(r"^([A-Z_][A-Z0-9_]*)=")


# --- Pasos y eventos ---------------------------------------------------------


@dataclass(frozen=True)
class Step:
    key: str
    title: str


REQUIREMENTS = Step("requisitos", "Revisar los requisitos")
CONFIGURATION = Step("configuracion", "Preparar la configuración")
IMAGES = Step("imagenes", "Construir las imágenes")
CONTAINERS = Step("contenedores", "Levantar los contenedores")
NODE_MODULES = Step("node-modules", "Revisar las dependencias del frontend")
BACKEND = Step("backend", "Esperar al servidor")
MIGRATIONS = Step("migraciones", "Aplicar las migraciones")
FRONTEND = Step("frontend", "Esperar a la interfaz web")
DOWN = Step("bajar", "Bajar los contenedores")

UP_STEPS = (
    REQUIREMENTS,
    CONFIGURATION,
    IMAGES,
    CONTAINERS,
    NODE_MODULES,
    BACKEND,
    MIGRATIONS,
    FRONTEND,
)
"""Los pasos de levantar, en orden: la ventana puede mostrarlos de entrada."""
DOWN_STEPS = (DOWN,)


class EventKind(enum.Enum):
    STARTED = "empezo"
    OUTPUT = "salida"
    DONE = "termino"
    FAILED = "fallo"


@dataclass(frozen=True)
class Event:
    step: Step
    kind: EventKind
    text: str = ""
    """OUTPUT: una linea de salida, para el "Ver detalle". DONE: como termino,
    en palabras simples (puede estar vacio). FAILED: el mensaje de error."""


Progress = Callable[[Event], None]
Output = Callable[[str], None]


# --- Errores -----------------------------------------------------------------


class ErrorKind(enum.Enum):
    REQUIREMENTS = "requisitos"
    CONFIGURATION = "configuracion"
    PORT_IN_USE = "puerto-ocupado"
    BUILD_FAILED = "construccion"
    START_FAILED = "contenedores"
    NOT_RESPONDING = "no-responde"
    MIGRATION_FAILED = "migracion"
    DOWN_FAILED = "bajar"
    SIMULATED_FPGA = "reactor-simulado"


class StackError(Exception):
    """Un paso fallo. `message` es para alguien que no sabe de Docker; el
    detalle tecnico ya salio como lineas de salida del paso."""

    def __init__(self, kind: ErrorKind, message: str) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message


@dataclass(frozen=True)
class Outcome:
    ok: bool
    url: str
    """URL del SSE en el navegador."""
    error: StackError | None = None
    step: Step | None = None
    """El paso que fallo."""


_PORT_BUSY_MARKERS = ("port is already allocated", "address already in use")
# La direccion del host antes del puerto: 127.0.0.1:5173, [::]:5173 o
# "tcp :5173" (cuando escucha en todas las interfaces).
_HOST_PORT = re.compile(
    r"(?:\b\d{1,3}(?:\.\d{1,3}){3}|\[[0-9a-fA-F:]*\]|\btcp[46]? ):(\d{1,5})\b"
)
_BUILD_FAILED = re.compile(r"failed to solve|failed to build|build failed", re.I)
# Lo que informa `npm ls` cuando el node_modules no coincide con package.json.
_NPM_LS_PROBLEMS = re.compile(r"ELSPROBLEMS|\b(?:missing|invalid|extraneous):")
_DEPENDENCY_FAILED = re.compile(r"container (\S+) (?:is unhealthy|exited \(\d+\))")


def busy_port(output: str) -> int | None:
    """El puerto ocupado segun el error de Docker, o None si no es ese error.

    Docker lo dice de varias formas segun la version:

        Bind for 127.0.0.1:5173 failed: port is already allocated
        failed to bind host port for 127.0.0.1:5173:172.18.0.5:5173/tcp: address already in use
        listen tcp4 127.0.0.1:5432: bind: address already in use
    """
    for line in output.splitlines():
        if any(marker in line.lower() for marker in _PORT_BUSY_MARKERS):
            match = _HOST_PORT.search(line)
            return int(match.group(1)) if match else 0
    return None


def port_in_use_error(profile: Profile, port: int, root: Path = REPO_ROOT) -> StackError:
    """Nombra la variable del .env que hay que cambiar."""
    for service in profile.services:
        if service.port_var and profile.published_port(service, root) == port:
            message = (
                f"El puerto {port} está ocupado por otro programa: cambie "
                f"{service.port_var} en el archivo .env de la carpeta del SSE."
            )
            if service.port_note:
                message += f" {service.port_note}"
            return StackError(ErrorKind.PORT_IN_USE, message)
    which = f"El puerto {port}" if port else "Un puerto que usa el SSE"
    return StackError(
        ErrorKind.PORT_IN_USE,
        f"{which} está ocupado por otro programa. Cierre ese programa o cambie el "
        "puerto en el archivo .env de la carpeta del SSE.",
    )


def translate_up_error(
    profile: Profile, result: CommandResult, root: Path = REPO_ROOT
) -> StackError:
    """El mensaje simple para un `docker compose up` que fallo."""
    output = f"{result.stdout}\n{result.stderr}"
    port = busy_port(output)
    if port is not None:
        return port_in_use_error(profile, port, root)
    if _BUILD_FAILED.search(output):
        return build_failed_error()
    if result.returncode == TIMED_OUT:
        return StackError(
            ErrorKind.START_FAILED,
            "Los contenedores del SSE tardaron demasiado en levantar. Vuelva a "
            "intentar; si sigue igual, revise el detalle.",
        )
    match = _DEPENDENCY_FAILED.search(output)
    if match:
        container = match.group(1)
        for service in profile.services:
            pattern = rf"{re.escape(profile.project)}[-_]{re.escape(service.name)}[-_]\d+"
            if re.fullmatch(pattern, container):
                return StackError(
                    ErrorKind.NOT_RESPONDING,
                    f"{service.display_name} no arrancó: no respondió a tiempo a su "
                    "chequeo de salud. Vuelva a levantar; si sigue igual, revise el "
                    "detalle.",
                )
    return StackError(
        ErrorKind.START_FAILED,
        "No se pudieron levantar los contenedores del SSE. Revise el detalle.",
    )


def build_failed_error() -> StackError:
    return StackError(
        ErrorKind.BUILD_FAILED,
        "Falló la construcción de las imágenes del SSE. Revise la conexión a "
        "internet y vuelva a intentar; si sigue igual, revise el detalle.",
    )


def migration_failed_error() -> StackError:
    return StackError(
        ErrorKind.MIGRATION_FAILED,
        "Falló una migración de la base de datos: el SSE no puede funcionar hasta "
        "corregirla. Revise el detalle.",
    )


def not_responding_error(name: str, timeout: float) -> StackError:
    return StackError(
        ErrorKind.NOT_RESPONDING,
        f"{name} no respondió en {timeout:g} s. Vuelva a levantar; si sigue igual, "
        "revise el detalle.",
    )


# --- Archivos .env -----------------------------------------------------------


def complete_env_files(
    root: Path = REPO_ROOT, examples: Sequence[str] = ENV_EXAMPLE_FILES
) -> list[str]:
    """Crea los .env que falten y agrega a los existentes las variables nuevas
    de su .env.example, con el valor de ejemplo. Nunca cambia un valor que ya
    esta. Devuelve lo que hizo, una linea por cambio."""
    changes: list[str] = []
    for example_name in examples:
        example = root / example_name
        env_name = example_name.removesuffix(".example")
        env = root / env_name
        if not example.is_file():
            continue
        if not env.exists():
            shutil.copyfile(example, env)
            changes.append(f"{env_name} creado desde {example_name}")
            continue

        env_text = env.read_text(encoding="utf-8", errors="replace")
        present = {
            match.group(1)
            for line in env_text.splitlines()
            if (match := _ENV_KEY.match(line))
        }
        new_lines: list[str] = []
        new_keys: list[str] = []
        for line in example.read_text(encoding="utf-8", errors="replace").splitlines():
            match = _ENV_KEY.match(line)
            if match and match.group(1) not in present:
                present.add(match.group(1))
                new_keys.append(match.group(1))
                new_lines.append(line)
        if not new_lines:
            continue
        addition = "" if not env_text or env_text.endswith("\n") else "\n"
        addition += f"\n# Agregadas por el lanzador del SSE desde {example_name}\n"
        addition += "\n".join(new_lines) + "\n"
        with env.open("a", encoding="utf-8") as stream:
            stream.write(addition)
        changes += [f"{env_name}: agregada {key} (valor de ejemplo)" for key in new_keys]
    return changes


# --- Huella de las imagenes --------------------------------------------------


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _ignored(relative: Path) -> bool:
    """Caches que no entran en la imagen: __pycache__, .pytest_cache, etc."""
    return any(
        part == "__pycache__" or (part.startswith(".") and part.endswith("cache"))
        for part in relative.parts[:-1]
    )


def build_fingerprint(root: Path = REPO_ROOT) -> str:
    """sha256 de lo que entra en las imagenes y no llega por bind mount.

    Los archivos se ordenan byte a byte, no segun el idioma del sistema: la
    huella es la misma en cualquier maquina.
    """
    names = list(BUILD_INPUT_FILES)
    for directory in BUILD_INPUT_DIRS:
        found = []
        for path in (root / directory).rglob("*"):
            relative = path.relative_to(root)
            if path.is_file() and not _ignored(relative):
                found.append(relative.as_posix())
        names += sorted(found)
    lines = []
    for name in names:
        path = root / name
        digest = _sha256(path) if path.is_file() else "falta"
        lines.append(f"{digest}  {name}\n")
    return hashlib.sha256("".join(lines).encode("utf-8")).hexdigest()


def git_dir(root: Path = REPO_ROOT) -> Path | None:
    """El directorio de git del repo, tambien en un worktree (.git es un archivo)."""
    dot_git = root / ".git"
    if dot_git.is_dir():
        return dot_git
    if dot_git.is_file():
        text = dot_git.read_text(encoding="utf-8", errors="replace").strip()
        if text.startswith("gitdir:"):
            path = Path(text.removeprefix("gitdir:").strip())
            return path if path.is_absolute() else (root / path).resolve()
    return None


def stamp_path(root: Path = REPO_ROOT) -> Path:
    """Donde se guarda la huella: en .git o, en una copia sin git (descargada
    como zip), en el cache del usuario."""
    directory = git_dir(root)
    if directory is not None:
        return directory / STAMP_NAME
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    key = hashlib.sha256(str(root.resolve()).encode("utf-8")).hexdigest()[:16]
    return cache / "sse-launcher" / f"{key}-{STAMP_NAME}"


# --- Pasos ------------------------------------------------------------------


def run_steps(
    steps: Sequence[tuple[Step, Callable[[Output], str]]],
    progress: Progress,
    url: str,
) -> Outcome:
    """Corre los pasos en orden e informa cada uno; corta en el primero que
    lanza StackError. Cada paso devuelve como termino, en palabras simples."""
    for step, action in steps:
        progress(Event(step, EventKind.STARTED))

        def out(line: str, step: Step = step) -> None:
            progress(Event(step, EventKind.OUTPUT, line))

        try:
            note = action(out)
        except StackError as error:
            progress(Event(step, EventKind.FAILED, error.message))
            return Outcome(False, url, error, step)
        progress(Event(step, EventKind.DONE, note))
    return Outcome(True, url)


def stream_command(
    runner: Runner, out: Output, args: Sequence[str], timeout: float
) -> CommandResult:
    """Ejecuta un comando y pasa su salida, linea por linea, al detalle del paso."""
    out(f"$ {shlex.join(args)}")
    result = runner.stream(args, out, timeout=timeout)
    if not result.ok:
        for line in result.stderr.splitlines():
            out(line)
        out(f"(código de salida {result.returncode})")
    return result


# --- Levantar y bajar --------------------------------------------------------


class Stack:
    """Levanta y baja el stack de un perfil."""

    def __init__(
        self,
        profile: Profile,
        runner: Runner,
        *,
        root: Path = REPO_ROOT,
        http_probe: Callable[[str], bool] = http_responds,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        group_state: Callable[[], GroupState] = docker_group_state,
        wait_timeout: float = WAIT_TIMEOUT,
        wait_poll: float = WAIT_POLL,
    ) -> None:
        self.profile = profile
        self.runner = runner
        self.root = root
        self.http_probe = http_probe
        self.sleep = sleep
        self.clock = clock
        self.group_state = group_state
        self.wait_timeout = wait_timeout
        self.wait_poll = wait_poll

    # Operaciones

    def up(self, progress: Progress, *, build: bool = False) -> Outcome:
        """Levanta el stack. `build` fuerza la reconstruccion de las imagenes."""
        actions: dict[Step, Callable[[Output], str]] = {
            REQUIREMENTS: self._requirements,
            CONFIGURATION: self._configuration,
            IMAGES: lambda out: self._images(out, force=build),
            CONTAINERS: self._containers,
            NODE_MODULES: self._node_modules,
            BACKEND: self._wait_backend,
            MIGRATIONS: self._migrations,
            FRONTEND: self._wait_frontend,
        }
        return self._run([(step, actions[step]) for step in UP_STEPS], progress)

    def down(self, progress: Progress) -> Outcome:
        """Baja el stack sin borrar volumenes, imagenes ni datos."""
        return self._run([(DOWN, self._down)], progress)

    def _run(
        self,
        steps: Sequence[tuple[Step, Callable[[Output], str]]],
        progress: Progress,
    ) -> Outcome:
        return run_steps(steps, progress, self.profile.url(self.root))

    # Comandos

    def compose(self, *args: str) -> list[str]:
        return self.profile.compose_command(*args, root=self.root)

    def _stream(self, out: Output, args: Sequence[str], timeout: float) -> CommandResult:
        return stream_command(self.runner, out, args, timeout)

    # Pasos

    def _requirements(self, out: Output) -> str:
        checks = check_requirements(self.runner, self.root, self.group_state)
        failed = [check for check in checks if check.failed]
        note = ""
        if [check.key for check in failed] == [DOCKER_DAEMON]:
            # Lo unico que falta es que Docker este andando: se arranca.
            out("Docker está apagado: arrancándolo.")
            started = start_docker(
                self.runner,
                sleep=self.sleep,
                clock=self.clock,
                group_state=self.group_state,
            )
            for line in started.detail.splitlines():
                out(line)
            if not started.ok:
                raise StackError(ErrorKind.REQUIREMENTS, started.message)
            note = started.message
            checks = check_requirements(self.runner, self.root, self.group_state)
            failed = [check for check in checks if check.failed]

        for check in checks:
            mark = "✓" if check.ok else ("✗" if check.failed else "·")
            out(f"{mark} {check.title}")
        if failed:
            # Uno que no sea "Docker apagado", si hay: ese ya se intento.
            first = next((c for c in failed if c.key != DOCKER_DAEMON), failed[0])
            for line in first.detail.splitlines():
                out(line)
            raise StackError(ErrorKind.REQUIREMENTS, first.message)
        return note

    def _configuration(self, out: Output) -> str:
        try:
            changes = complete_env_files(self.root)
        except OSError as exc:
            out(str(exc))
            raise StackError(
                ErrorKind.CONFIGURATION,
                "No se pudieron crear o completar los archivos de configuración "
                "(.env) en la carpeta del SSE. Revise el detalle.",
            ) from exc
        for change in changes:
            out(change)
        return "Se actualizaron los archivos .env." if changes else "Sin cambios."

    def _images(self, out: Output, *, force: bool) -> str:
        stamp = stamp_path(self.root)
        fingerprint = build_fingerprint(self.root)
        try:
            previous = stamp.read_text(encoding="utf-8").strip()
        except OSError:
            previous = ""
        if force:
            out("Reconstrucción pedida.")
        elif previous == fingerprint:
            return "Las imágenes están al día."
        elif previous:
            out("Cambiaron las dependencias o los Dockerfiles.")
        else:
            out("No hay una construcción anterior registrada.")

        result = self._stream(out, self.compose("build"), BUILD_TIMEOUT)
        if not result.ok:
            raise build_failed_error()
        try:
            stamp.parent.mkdir(parents=True, exist_ok=True)
            stamp.write_text(fingerprint + "\n", encoding="utf-8")
        except OSError as exc:
            # No es grave: la proxima vez vuelve a construir.
            out(f"No se pudo guardar la huella de la construcción: {exc}")
        return "Imágenes construidas."

    def _containers(self, out: Output) -> str:
        notes = []
        # Un servicio marcado unhealthy hace fallar `up -d` en el acto aunque
        # ya se haya recuperado: Compose no espera a una dependencia
        # unhealthy, y Docker recien cambia la marca en el proximo chequeo. Al
        # reiniciarlo vuelve a "starting", y a eso Compose si lo espera.
        unhealthy = self._services(out, unhealthy=True)
        if unhealthy:
            out(
                "No respondían a su chequeo de salud: "
                f"{self._names(unhealthy)}. Se reinician."
            )
            result = self._stream(out, self.compose("restart", *unhealthy), UP_TIMEOUT)
            if not result.ok:
                raise translate_up_error(self.profile, result, self.root)
            notes.append("Se reiniciaron los servicios que no respondían.")

        result = self._stream(out, self.compose("up", "-d"), UP_TIMEOUT)
        if not result.ok:
            raise translate_up_error(self.profile, result, self.root)

        # Un contenedor que no pudo arrancar porque su puerto estaba ocupado
        # queda creado, y Docker lo arranca despues SIN publicar el puerto
        # (Docker Engine 29): anda, pero no se lo alcanza desde el navegador.
        # `up -d` no lo recrea porque su configuracion no cambio.
        broken = self._services(out, without_port=True)
        if broken:
            out(
                "Quedaron andando sin su puerto publicado (un intento anterior "
                f"encontró el puerto ocupado): {self._names(broken)}. Se recrean."
            )
            args = self.compose("up", "-d", "--force-recreate", "--no-deps", *broken)
            result = self._stream(out, args, UP_TIMEOUT)
            if not result.ok:
                raise translate_up_error(self.profile, result, self.root)
            still = self._services(out, without_port=True)
            if still:
                raise StackError(
                    ErrorKind.START_FAILED,
                    f"{self._names(still)}: Docker no publicó su puerto. Baje el SSE "
                    "y vuelva a levantarlo; si sigue igual, revise el detalle.",
                )
            notes.append("Se recrearon los contenedores que habían quedado sin su puerto.")
        return " ".join(notes)

    def _running_containers(self, out: Output) -> list[Container] | None:
        """Los contenedores andando, o None (y el detalle) si no se pudo consultar."""
        ps = self.runner.run(self.compose("ps", "--format", "json"), timeout=PS_TIMEOUT)
        try:
            containers = parse_ps(ps.stdout) if ps.ok else None
        except (ValueError, TypeError):
            containers = None
        if containers is None:
            out("No se pudo revisar el estado de los contenedores:")
            for line in ps.detail().splitlines():
                out(line)
        return containers

    def _names(self, services: Sequence[str]) -> str:
        return ", ".join(self.profile.service(name).display_name for name in services)

    def _services(
        self, out: Output, *, unhealthy: bool = False, without_port: bool = False
    ) -> list[str]:
        """Servicios del perfil andando que estan unhealthy o sin su puerto
        publicado. Si no se puede consultar, ninguno: no impide levantar."""
        containers = self._running_containers(out)
        if containers is None:
            return []
        found = set()
        for container in containers:
            try:
                service = self.profile.service(container.service)
            except KeyError:
                continue
            if container.state != "running":
                continue
            if unhealthy and container.health == "unhealthy":
                found.add(service.name)
            if without_port and service.port_var and container.published_ports == ():
                found.add(service.name)
        # En el orden del perfil, para que los mensajes salgan siempre igual.
        return [s.name for s in self.profile.services if s.name in found]

    def _node_modules(self, out: Output) -> str:
        # `npm ls` falla si falta o no coincide alguna dependencia de
        # package.json. Su salida es larga: se muestra solo si falla.
        args = self.compose("exec", "-T", "frontend", "npm", "ls", "--depth=0")
        out(f"$ {shlex.join(args)}")
        check = self.runner.run(args, timeout=NPM_LS_TIMEOUT)
        if check.ok:
            return "Al día."
        for stream in (check.stdout, check.stderr):
            for line in stream.splitlines():
                out(line)
        out(f"(código de salida {check.returncode})")
        if _NPM_LS_PROBLEMS.search(f"{check.stdout}\n{check.stderr}"):
            out("Hay que renovar el node_modules del frontend.")
        else:
            # `npm ls` no llego a revisar nada: casi siempre, el frontend se
            # cayo al arrancar. Unas dependencias viejas son la causa mas
            # comun de eso, y renovarlas no rompe nada.
            out(
                "No se pudieron revisar las dependencias del frontend (puede que "
                "no esté andando): se renuevan por las dudas."
            )
        renew = self._stream(
            out, self.compose("up", "-d", "--no-deps", "-V", "frontend"), UP_TIMEOUT
        )
        if not renew.ok:
            raise translate_up_error(self.profile, renew, self.root)
        return "Renovado."

    def _wait(self, out: Output, url: str, name: str) -> str:
        out(f"Esperando una respuesta de {url} (hasta {self.wait_timeout:g} s).")
        deadline = self.clock() + self.wait_timeout
        while True:
            if self.http_probe(url):
                return "Responde."
            if self.clock() >= deadline:
                break
            self.sleep(self.wait_poll)
        project = self.profile.project
        out(f"No respondió. Para ver sus mensajes: docker compose -p {project} logs")
        raise not_responding_error(name, self.wait_timeout)

    def _wait_backend(self, out: Output) -> str:
        backend = self.profile.service("backend")
        port = self.profile.published_port(backend, self.root)
        return self._wait(out, f"http://localhost:{port}/health", "El servidor (backend)")

    def _wait_frontend(self, out: Output) -> str:
        return self._wait(
            out, self.profile.url(self.root) + "/", "La interfaz web (frontend)"
        )

    def _migrations(self, out: Output) -> str:
        args = self.compose("exec", "-T", "backend", "alembic", "upgrade", "head")
        result = self._stream(out, args, MIGRATE_TIMEOUT)
        if not result.ok:
            raise migration_failed_error()
        applied = result.stdout.count("Running upgrade")
        if not applied:
            return "La base ya estaba al día."
        return "Se aplicó 1 migración." if applied == 1 else f"Se aplicaron {applied} migraciones."

    def _down(self, out: Output) -> str:
        checks = check_requirements(self.runner, self.root, self.group_state)
        failed = [c for c in checks if c.failed and c.key in DOCKER_CHECKS]
        if [check.key for check in failed] == [DOCKER_DAEMON]:
            out("Docker está apagado: no hay contenedores andando.")
            return "El SSE ya estaba abajo."
        if failed:
            for line in failed[0].detail.splitlines():
                out(line)
            raise StackError(ErrorKind.REQUIREMENTS, failed[0].message)

        result = self._stream(out, self.compose("down"), DOWN_TIMEOUT)
        if not result.ok:
            raise StackError(
                ErrorKind.DOWN_FAILED, "No se pudo bajar el SSE. Revise el detalle."
            )
        return "Los datos se conservan."
