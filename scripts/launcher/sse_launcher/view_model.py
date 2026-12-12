"""Que muestra la ventana en cada estado, sin tkinter.

La ventana (app.py) solo dibuja lo que se decide aca: el texto y el color del
estado general, los botones y si estan habilitados, el estado de cada
servicio, el del reactor simulado y el avance de la operacion en curso. Asi
se testea sin pantalla.

El color nunca va solo: cada estado tiene su texto y su simbolo.
"""

from __future__ import annotations

import enum
from collections.abc import Sequence
from dataclasses import dataclass

from .fpga import START_STEPS, STOP_STEPS, ReactorState, ReactorStatus, realtime_url
from .profiles import Profile
from .requirements import DOCKER_DAEMON
from .stack import DOWN_STEPS, UP_STEPS, Event, EventKind, Outcome, Step
from .status import ServiceState, StackState, StackStatus


class Tone(enum.Enum):
    """Color de un estado: el del texto y el del fondo en que se lo resalta.

    Los del texto tienen contraste AA (4,5:1 o mas) sobre su fondo, sobre el
    blanco y sobre el gris del tema de la ventana (#dcdad5, el de "clam").
    """

    OK = ("#116329", "#dafbe1")
    WORKING = ("#0550ae", "#ddf4ff")
    WARNING = ("#7d4e00", "#fff8c5")
    ERROR = ("#a40e26", "#ffebe9")
    NEUTRAL = ("#424a53", "#eaeef2")

    @property
    def color(self) -> str:
        return self.value[0]

    @property
    def background(self) -> str:
        return self.value[1]


class Action(enum.Enum):
    """Lo que hacen los botones, con su texto."""

    UP = "Levantar"
    DOWN = "Bajar"
    FPGA_START = "Encender reactor"
    FPGA_STOP = "Apagar reactor"
    STOP_AND_DOWN = "Apagar y bajar"

    @property
    def label(self) -> str:
        return self.value


OPEN_LABEL = "Abrir SSE"


@dataclass(frozen=True)
class ServiceRow:
    name: str
    state: str
    symbol: str
    tone: Tone
    detail: str = ""


@dataclass(frozen=True)
class WindowView:
    title: str
    """El estado general, en una o dos palabras ("Levantado")."""
    symbol: str
    message: str
    """Que significa y que se puede hacer, en palabras simples."""
    tone: Tone
    notes: tuple[str, ...]
    """Los requisitos que fallan, con lo que hay que hacer."""
    detail: str
    """Detalle tecnico del estado, para el "Ver detalle"."""
    actions: tuple[Action, ...]
    """Los botones a mostrar; el primero es el principal."""
    actions_enabled: bool
    open_enabled: bool
    url: str
    services: tuple[ServiceRow, ...]


_SERVICE_LOOK: dict[ServiceState, tuple[str, Tone]] = {
    ServiceState.RUNNING: ("✓", Tone.OK),
    ServiceState.STARTING: ("…", Tone.WORKING),
    ServiceState.STOPPED: ("○", Tone.NEUTRAL),
    ServiceState.ERROR: ("✗", Tone.ERROR),
    ServiceState.UNKNOWN: ("?", Tone.NEUTRAL),
}

# Estado general: simbolo, tono, mensaje y botones. Con "Parcial", "Con
# errores" e "Iniciando" se ofrecen los dos: "Levantar" completa lo que falta
# (o espera a que termine de arrancar) y "Bajar" detiene todo.
_STATE_LOOK: dict[StackState, tuple[str, Tone, str, tuple[Action, ...]]] = {
    StackState.DOWN: (
        "○",
        Tone.NEUTRAL,
        "El SSE no está funcionando. «Levantar» lo pone en marcha.",
        (Action.UP,),
    ),
    StackState.STARTING: (
        "↻",
        Tone.WORKING,
        "Algunos servicios todavía están arrancando. «Levantar» espera a que "
        "terminen y completa lo que falte.",
        (Action.UP, Action.DOWN),
    ),
    StackState.UP: (
        "✓",
        Tone.OK,
        "El SSE está funcionando. «Abrir SSE» lo abre en el navegador.",
        (Action.DOWN,),
    ),
    StackState.PARTIAL: (
        "◐",
        Tone.WARNING,
        "Algunos servicios están funcionando y otros no. «Levantar» completa lo "
        "que falta; «Bajar» detiene todo.",
        (Action.UP, Action.DOWN),
    ),
    StackState.ERROR: (
        "✗",
        Tone.ERROR,
        "Algún servicio falló. «Levantar» lo vuelve a poner en marcha; «Bajar» "
        "detiene todo.",
        (Action.UP, Action.DOWN),
    ),
    StackState.DOCKER_UNAVAILABLE: (
        "✗",
        Tone.ERROR,
        "Sin Docker no se puede usar el SSE.",
        (Action.UP,),
    ),
    StackState.UNKNOWN: (
        "?",
        Tone.ERROR,
        "No se pudo consultar el estado de los servicios. «Levantar» vuelve a "
        "intentarlo; el error está en «Ver detalle».",
        (Action.UP,),
    ),
}

_DOCKER_OFF_MESSAGE = (
    "Docker está apagado. «Levantar» lo arranca; puede pedir la contraseña."
)

_RUNNING_LOOK: dict[Action, tuple[str, str]] = {
    Action.UP: (
        "Levantando…",
        "Se está poniendo en marcha el SSE. La primera vez tarda unos minutos "
        "porque construye las imágenes.",
    ),
    Action.DOWN: (
        "Bajando…",
        "Se están deteniendo los servicios. Las operaciones registradas y los "
        "demás datos se conservan.",
    ),
    Action.FPGA_START: (
        "Encendiendo el reactor simulado…",
        "Se publica la señal de encendido y se espera a que el SSE abra la "
        "operación.",
    ),
    Action.FPGA_STOP: (
        "Apagando el reactor simulado…",
        "Se publica la señal de apagado y se espera a que el SSE cierre la "
        "operación.",
    ),
    Action.STOP_AND_DOWN: (
        "Apagando y bajando…",
        "Se apaga el reactor simulado y, con la operación cerrada, se detienen "
        "los servicios. Los datos se conservan.",
    ),
}


def _service_rows(profile: Profile, status: StackStatus | None) -> tuple[ServiceRow, ...]:
    if status is None:
        symbol, tone = _SERVICE_LOOK[ServiceState.UNKNOWN]
        return tuple(
            ServiceRow(s.display_name, "Consultando…", symbol, tone)
            for s in profile.services
        )
    rows = []
    for service in status.services:
        symbol, tone = _SERVICE_LOOK[service.state]
        rows.append(
            ServiceRow(
                service.display_name, service.state.label, symbol, tone, service.detail
            )
        )
    return tuple(rows)


def _status_detail(status: StackStatus) -> str:
    parts = [
        f"{check.title}:\n{check.detail}" for check in status.failed_checks if check.detail
    ]
    if status.detail:
        parts.append(status.detail)
    return "\n\n".join(parts)


def window_view(
    profile: Profile, status: StackStatus | None, running: Action | None = None
) -> WindowView:
    """Lo que muestra la ventana.

    `status` es None hasta que termina la primera consulta. Mientras corre una
    operacion (`running`), el estado general dice cual es y todos los botones
    quedan deshabilitados, sin cambiar cuales se ven.
    """
    services = _service_rows(profile, status)
    url = status.url if status is not None else profile.url()

    if status is None:
        symbol, tone, message, actions = "↻", Tone.NEUTRAL, "", (Action.UP,)
        title = "Consultando…"
        notes: tuple[str, ...] = ()
        detail = ""
    else:
        symbol, tone, message, actions = _STATE_LOOK[status.state]
        title = status.state.label
        notes = tuple(check.message for check in status.failed_checks if check.message)
        detail = _status_detail(status)
        if status.state is StackState.DOCKER_UNAVAILABLE and [
            check.key for check in status.failed_checks
        ] == [DOCKER_DAEMON]:
            # Lo unico que falta es arrancarlo, y eso lo hace "Levantar".
            message, notes = _DOCKER_OFF_MESSAGE, ()

    if running is not None:
        title, message = _RUNNING_LOOK[running]
        return WindowView(
            title=title,
            symbol="↻",
            message=message,
            tone=Tone.WORKING,
            notes=(),
            detail="",
            actions=actions,
            actions_enabled=False,
            open_enabled=False,
            url=url,
            services=services,
        )

    return WindowView(
        title=title,
        symbol=symbol,
        message=message,
        tone=tone,
        notes=notes,
        detail=detail,
        actions=actions,
        actions_enabled=status is not None,
        open_enabled=status is not None and status.state is StackState.UP,
        url=url,
        services=services,
    )


# --- Reactor simulado --------------------------------------------------------


REACTOR_TITLE = "Reactor simulado"
REACTOR_NOTICE = "No controla el reactor real."
"""Va arriba de la seccion, siempre a la vista: nadie tiene que creer que
esta encendiendo el RA-0."""
NAME_LABEL = "Nombre del ensayo"
OPERATOR_LABEL = "Operador"
REALTIME_LABEL = "Ver tiempo real"


@dataclass(frozen=True)
class ReactorView:
    state: str
    symbol: str
    tone: Tone
    message: str
    """Que significa y que se puede hacer."""
    info: tuple[str, ...]
    """Datos del ensayo en curso, si la señal los trae."""
    detail: str
    """Por que es Desconocido, para el "Ver detalle". Vacio en los demas."""
    action: Action
    """Encender o apagar, segun el estado."""
    action_enabled: bool
    fields_visible: bool
    """Los campos opcionales de nombre y operador: solo para encender, y no
    con el stack abajo, donde no sirven."""
    realtime_visible: bool
    realtime_url: str


# Mensajes cortos, al lado del estado: la seccion tiene que entrar, con el
# progreso y su detalle abiertos, en una pantalla de 768 px de alto. Los
# botones ya dicen que hace cada uno.
_REACTOR_LOOK: dict[ReactorState, tuple[str, Tone, str]] = {
    ReactorState.ON: ("●", Tone.OK, "Registrando una operación."),
    ReactorState.OFF: ("○", Tone.NEUTRAL, "Nombre y operador son opcionales."),
    ReactorState.NO_SIGNAL: ("○", Tone.NEUTRAL, "Nunca se publicó una señal."),
    ReactorState.UNKNOWN: ("?", Tone.NEUTRAL, ""),
}


def reactor_view(
    profile: Profile,
    status: StackStatus | None,
    reactor: ReactorStatus | None,
    running: Action | None = None,
) -> ReactorView | None:
    """La seccion del reactor simulado, o None si el perfil no lo tiene.

    El boton depende del estado: "Apagar reactor" con Encendido, "Encender
    reactor" con cualquier otro (con Desconocido y el stack levantado, la
    señal no se pudo leer o interpretar, y encender la reemplaza). Se habilita
    solo con el stack levantado y sin otra operacion en curso.
    """
    if not profile.simulated_fpga:
        return None
    if reactor is None:
        symbol, tone, message = "↻", Tone.NEUTRAL, ""
        state, info, detail = "Consultando…", (), ""
        on = False
    else:
        symbol, tone, message = _REACTOR_LOOK[reactor.state]
        state = reactor.state.label
        on = reactor.state is ReactorState.ON
        message = reactor.message or message
        info = tuple(
            f"{label}: {value}"
            for label, value in ((NAME_LABEL, reactor.name), (OPERATOR_LABEL, reactor.operator))
            if value
        )
        # El retenido de los demas estados no ayuda a decidir nada: el
        # detalle queda para cuando hay que averiguar que paso.
        detail = reactor.detail if reactor.state is ReactorState.UNKNOWN else ""
    stack_up = status is not None and status.state is StackState.UP
    enabled = stack_up and running is None and reactor is not None
    action = Action.FPGA_STOP if on else Action.FPGA_START
    return ReactorView(
        state=state,
        symbol=symbol,
        tone=tone,
        message=message,
        info=info,
        detail=detail,
        action=action,
        action_enabled=enabled,
        # Mientras se consulta (status None) quedan como estaban a la vista.
        fields_visible=action is Action.FPGA_START and (status is None or stack_up),
        realtime_visible=on and stack_up,
        realtime_url=realtime_url(profile) if status is None else f"{status.url}/realtime",
    )


def down_needs_confirmation(reactor: ReactorStatus | None) -> bool:
    """"Bajar" pregunta antes solo con el reactor simulado encendido."""
    return reactor is not None and reactor.state is ReactorState.ON


DOWN_CONFIRM_TITLE = "El reactor simulado está encendido"
DOWN_CONFIRM_MESSAGE = (
    "Hay una operación en curso. «Apagar y bajar» la cierra (queda en "
    "Históricos) y después baja el SSE.\n\n"
    "Si lo baja sin apagar, la señal de encendido queda publicada: al volver a "
    "levantar el SSE, sigue registrando. La operación de antes se cierra con la "
    "hora en que vuelva a levantarlo y los datos siguen en una nueva."
)


def closing_warning(action: Action) -> str:
    """Lo que avisa cerrar la ventana con una operacion en curso."""
    if action in (Action.UP, Action.DOWN, Action.STOP_AND_DOWN):
        doing = {
            Action.UP: "levantando el SSE",
            Action.DOWN: "bajando el SSE",
            Action.STOP_AND_DOWN: "apagando el reactor simulado y bajando el SSE",
        }[action]
        return (
            f"Se está {doing}. Si cierra la ventana ahora, el SSE puede quedar "
            "a medias. La próxima vez, «Levantar» completa lo que falte."
        )
    doing = "encendiendo" if action is Action.FPGA_START else "apagando"
    return (
        f"Se está {doing} el reactor simulado. Si cierra la ventana ahora, la "
        "señal puede publicarse igual: al volver a abrir el lanzador, la sección "
        "«Reactor simulado» muestra cómo quedó."
    )


# --- Avance de una operacion -------------------------------------------------


class StepState(enum.Enum):
    PENDING = ("Pendiente", "·", Tone.NEUTRAL)
    RUNNING = ("En curso", "…", Tone.WORKING)
    DONE = ("Listo", "✓", Tone.OK)
    FAILED = ("Falló", "✗", Tone.ERROR)

    @property
    def label(self) -> str:
        return self.value[0]

    @property
    def symbol(self) -> str:
        return self.value[1]

    @property
    def tone(self) -> Tone:
        return self.value[2]


@dataclass(frozen=True)
class StepRow:
    title: str
    state: StepState
    note: str = ""
    """Como termino, en palabras simples (puede estar vacio)."""


_STEPS: dict[Action, tuple[Step, ...]] = {
    Action.UP: UP_STEPS,
    Action.DOWN: DOWN_STEPS,
    Action.FPGA_START: START_STEPS,
    Action.FPGA_STOP: STOP_STEPS,
    Action.STOP_AND_DOWN: STOP_STEPS + DOWN_STEPS,
}


def steps_for(action: Action) -> tuple[Step, ...]:
    return _STEPS[action]


_DATA_KEPT = "Las operaciones registradas y los demás datos se conservan."
_SUCCESS: dict[Action, str] = {
    Action.UP: "Listo: el SSE está levantado.",
    Action.DOWN: f"Listo: el SSE está abajo. {_DATA_KEPT}",
    Action.FPGA_START: (
        "Listo: el reactor simulado está encendido. «Ver tiempo real» muestra "
        "los datos."
    ),
    Action.FPGA_STOP: (
        "Listo: el reactor simulado está apagado. La operación quedó en Históricos."
    ),
    Action.STOP_AND_DOWN: (
        f"Listo: la operación quedó en Históricos y el SSE está abajo. {_DATA_KEPT}"
    ),
}
# Cuando no se sabe que paso fallo (un error inesperado del lanzador).
_FAILURE: dict[Action, str] = {
    Action.UP: "No se pudo levantar el SSE.",
    Action.DOWN: "No se pudo bajar el SSE.",
    Action.FPGA_START: "No se pudo encender el reactor simulado.",
    Action.FPGA_STOP: "No se pudo apagar el reactor simulado.",
    Action.STOP_AND_DOWN: "No se pudo apagar el reactor simulado y bajar el SSE.",
}
UNEXPECTED_ERROR = (
    "Ocurrió un error inesperado en el lanzador. El detalle está en «Ver detalle»."
)


def detail_line(event: Event) -> str:
    """La linea que agrega un evento al "Ver detalle"."""
    if event.kind is EventKind.STARTED:
        return f"==> {event.step.title}"
    if event.kind is EventKind.OUTPUT:
        return f"    {event.text}"
    if event.kind is EventKind.DONE:
        return f"  ✓ {event.text or 'Listo.'}"
    return f"  ✗ {event.text}"


class OperationProgress:
    """Avance de levantar o bajar: cada paso con su marca, la salida de los
    comandos y, al final, como termino.

    Lo alimenta la ventana con los eventos del nucleo, siempre desde su hilo.
    """

    def __init__(self, action: Action, steps: Sequence[Step] | None = None) -> None:
        self.action = action
        self._steps = tuple(steps if steps is not None else steps_for(action))
        self._states = {step: StepState.PENDING for step in self._steps}
        self._notes = {step: "" for step in self._steps}
        self.detail_lines: list[str] = []
        self.finished = False
        self.ok: bool | None = None
        self.error_message = ""
        self.failed_step: Step | None = None

    def apply(self, event: Event) -> None:
        self.detail_lines.append(detail_line(event))
        if event.step not in self._states:
            return
        if event.kind is EventKind.STARTED:
            self._states[event.step] = StepState.RUNNING
        elif event.kind is EventKind.DONE:
            self._states[event.step] = StepState.DONE
            self._notes[event.step] = event.text
        elif event.kind is EventKind.FAILED:
            self._states[event.step] = StepState.FAILED

    def finish(self, outcome: Outcome) -> None:
        self.finished = True
        self.ok = outcome.ok
        if outcome.error is not None:
            self.error_message = outcome.error.message
        self.failed_step = outcome.step

    def crash(self, detail: str) -> None:
        """El nucleo lanzo una excepcion que no esperaba."""
        self.finished = True
        self.ok = False
        self.error_message = UNEXPECTED_ERROR
        for step, state in self._states.items():
            if state is StepState.RUNNING:
                self._states[step] = StepState.FAILED
        self.detail_lines.extend(detail.rstrip().splitlines())

    @property
    def steps(self) -> tuple[StepRow, ...]:
        return tuple(
            StepRow(step.title, self._states[step], self._notes[step])
            for step in self._steps
        )

    @property
    def summary(self) -> tuple[str, str, Tone]:
        """Lo que va arriba del panel: titulo, mensaje y tono. Si algo fallo,
        el mensaje simple del error."""
        if not self.finished:
            current = [
                (number, step)
                for number, step in enumerate(self._steps, 1)
                if self._states[step] is StepState.RUNNING
            ]
            if not current:
                return _RUNNING_LOOK[self.action][0], "", Tone.WORKING
            number, step = current[-1]
            title = f"Paso {number} de {len(self._steps)}: {step.title}"
            return title, "", Tone.WORKING
        if self.ok:
            return _SUCCESS[self.action], "", Tone.OK
        # Como en la linea de comandos: que paso fallo y, abajo, por que. El
        # mensaje del error ya suele decir "No se pudo ...".
        if self.failed_step is not None:
            title = f"Falló «{self.failed_step.title}»"
        else:
            title = _FAILURE[self.action]
        return title, self.error_message, Tone.ERROR
