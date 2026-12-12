"""Que muestra la ventana en cada estado, sin tkinter.

La ventana (app.py) solo dibuja lo que se decide aca: el texto y el color del
estado general, los botones y si estan habilitados, el estado de cada
servicio y el avance de la operacion en curso. Asi se testea sin pantalla.

El color nunca va solo: cada estado tiene su texto y su simbolo.
"""

from __future__ import annotations

import enum
from collections.abc import Sequence
from dataclasses import dataclass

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
    """Lo que hacen los botones principales, con su texto."""

    UP = "Levantar"
    DOWN = "Bajar"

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


def steps_for(action: Action) -> tuple[Step, ...]:
    return UP_STEPS if action is Action.UP else DOWN_STEPS


_SUCCESS: dict[Action, str] = {
    Action.UP: "Listo: el SSE está levantado.",
    Action.DOWN: (
        "Listo: el SSE está abajo. Las operaciones registradas y los demás "
        "datos se conservan."
    ),
}
# Cuando no se sabe que paso fallo (un error inesperado del lanzador).
_FAILURE: dict[Action, str] = {
    Action.UP: "No se pudo levantar el SSE.",
    Action.DOWN: "No se pudo bajar el SSE.",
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
