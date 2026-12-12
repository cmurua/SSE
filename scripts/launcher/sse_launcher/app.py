"""Ventana del lanzador del SSE (tkinter).

Levanta y baja el SSE, muestra como esta cada servicio y lo abre en el
navegador. En el perfil de desarrollo, ademas, enciende y apaga el reactor
simulado. Que texto, color y botones corresponden a cada estado lo decide
view_model.py; aca solo se dibuja.

Las consultas y las operaciones corren en otros hilos y le pasan sus
resultados a la ventana por una cola: tkinter se toca solo desde el hilo
principal. Sin operacion en curso el estado se consulta cada 5 s, asi la
ventana refleja tambien lo que se haga desde la terminal.

Cerrar la ventana no toca el stack ni el reactor simulado (ver
docs/decisions/0009-lanzador-del-sse.md).
"""

from __future__ import annotations

import argparse
import fcntl
import os
import queue
import tempfile
import threading
import tkinter as tk
import traceback
import webbrowser
from collections.abc import Sequence
from pathlib import Path
from tkinter import font as tkfont
from tkinter import messagebox, ttk
from tkinter.scrolledtext import ScrolledText
from typing import IO

from .commands import Runner, SubprocessRunner
from .fpga import (
    STACK_DOWN_MESSAGE,
    ReactorStatus,
    SimulatedReactor,
    get_reactor_status,
    stop_and_down,
    unknown,
)
from .profiles import DEFAULT_PROFILE, PROFILES, Profile
from .stack import Event, Outcome, Stack
from .status import ServiceState, ServiceStatus, StackState, StackStatus, get_status
from .view_model import (
    DOWN_CONFIRM_MESSAGE,
    DOWN_CONFIRM_TITLE,
    NAME_LABEL,
    OPEN_LABEL,
    OPERATOR_LABEL,
    REACTOR_NOTICE,
    REACTOR_TITLE,
    REALTIME_LABEL,
    Action,
    OperationProgress,
    ReactorView,
    StepState,
    Tone,
    WindowView,
    closing_warning,
    down_needs_confirmation,
    reactor_view,
    window_view,
)

APP_TITLE = "Lanzador del SSE"
WINDOW_CLASS = "sse-ra0"
"""Nombre de la aplicacion para el sistema de ventanas. Tk lo pone en
WM_CLASS como ("sse-ra0", "Sse-ra0"): el acceso directo usa la clase,
"Sse-ra0", en StartupWMClass (sse-ra0.desktop.in) para que el dock agrupe la
ventana con su icono."""

REFRESH_MS = 5000
POLL_MS = 100
WRAP = 480
"""Ancho, en pixeles, en el que se cortan los textos largos."""
MIN_WIDTH = 560
REACTOR_WRAP = 250
"""Ancho de los textos de la seccion del reactor, que va al lado de los servicios."""

LOCK_NAME = "sse-launcher.lock"


# --- Una sola ventana a la vez -----------------------------------------------


def lock_path() -> Path:
    """El lock va en $XDG_RUNTIME_DIR (privado de cada usuario, se borra al
    cerrar la sesion); sin el, en el directorio temporal, con el uid."""
    runtime = os.environ.get("XDG_RUNTIME_DIR", "")
    if runtime and Path(runtime).is_dir():
        return Path(runtime) / LOCK_NAME
    return Path(tempfile.gettempdir()) / f"sse-launcher-{os.getuid()}.lock"


class AlreadyRunning(Exception):
    pass


def acquire_lock(path: Path) -> IO[str] | None:
    """Toma el lock de la ventana y lo devuelve: se suelta al cerrar el
    archivo, o solo si el proceso termina (aunque sea de golpe).

    Lanza AlreadyRunning si otra ventana lo tiene. Si no se puede ni abrir el
    archivo (p. ej. otro usuario lo creo en /tmp), devuelve None: es mejor
    abrir sin lock que no poder abrir la ventana.
    """
    try:
        fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    except OSError:
        return None
    handle = os.fdopen(fd, "r+", encoding="utf-8")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        raise AlreadyRunning(str(path)) from None
    except OSError:
        handle.close()
        return None
    return handle


# --- Ventana -----------------------------------------------------------------


def _show(widget: tk.Widget, visible: bool) -> None:
    """Muestra u oculta un widget del grid sin perder su fila."""
    if visible:
        widget.grid()
    else:
        widget.grid_remove()


def _unknown_status(profile: Profile, detail: str) -> StackStatus:
    """El estado cuando la consulta lanzo una excepcion inesperada."""
    services = tuple(ServiceStatus(s, ServiceState.UNKNOWN) for s in profile.services)
    return StackStatus(profile, StackState.UNKNOWN, services, profile.url(), (), detail)


def query_reactor(
    profile: Profile, runner: Runner, status: StackStatus
) -> ReactorStatus | None:
    """El estado del reactor simulado, o None si el perfil no lo tiene. Se
    lee del broker solo si esta funcionando: si no, es Desconocido."""
    if not profile.simulated_fpga:
        return None
    mqtt = [s for s in status.services if s.service.name == "mqtt"]
    if not mqtt or mqtt[0].state is not ServiceState.RUNNING:
        return unknown(STACK_DOWN_MESSAGE)
    try:
        return get_reactor_status(profile, runner)
    except Exception:  # noqa: BLE001 - se muestra en "Ver detalle"
        return unknown(
            "No se pudo leer la señal. El error está en el detalle.",
            traceback.format_exc(),
        )


DOWN_CHOICES = (
    (Action.STOP_AND_DOWN.label, Action.STOP_AND_DOWN),
    ("Bajar sin apagar", Action.DOWN),
    ("Cancelar", None),
)
"""Las opciones de "Bajar" con el reactor encendido; la primera es la que
queda elegida."""


def ask_down(parent: tk.Misc) -> Action | None:
    """Pregunta como bajar con el reactor simulado encendido. Devuelve la
    accion elegida, o None si se cancela (tambien con Escape o cerrando)."""
    return ask_choice(parent, DOWN_CONFIRM_TITLE, DOWN_CONFIRM_MESSAGE, DOWN_CHOICES)


def ask_choice(
    parent: tk.Misc,
    title: str,
    message: str,
    choices: Sequence[tuple[str, Action | None]],
) -> Action | None:
    """Un dialogo modal con un boton por opcion (messagebox no permite elegir
    sus textos). Enter elige la opcion con el foco, que empieza en la primera;
    Escape y cerrar, la ultima."""
    dialog = tk.Toplevel(parent)
    dialog.title(title)
    dialog.transient(parent.winfo_toplevel())
    dialog.resizable(False, False)
    body = ttk.Frame(dialog, padding=(16, 14))
    body.pack(fill="both", expand=True)
    ttk.Label(body, text=title, font=tkfont.nametofont("TkHeadingFont")).pack(anchor="w")
    ttk.Label(body, text=message, wraplength=WRAP, justify="left").pack(
        anchor="w", pady=(6, 12)
    )
    row = ttk.Frame(body)
    row.pack(fill="x")
    result: list[Action | None] = [choices[-1][1]]

    def choose(value: Action | None) -> None:
        result[0] = value
        dialog.destroy()

    buttons: list[tuple[ttk.Button, Action | None]] = []
    for index, (label, value) in enumerate(choices):
        button = ttk.Button(
            row,
            text=label,
            style="Primary.TButton" if index == 0 else "TButton",
            command=lambda value=value: choose(value),
        )
        button.pack(side="left", padx=(0, 8))
        buttons.append((button, value))

    def on_return(_event: object) -> None:
        # En el dialogo y no en cada boton: si el foco quedo en el dialogo
        # mismo (depende del gestor de ventanas), Enter elige la primera.
        focused = dialog.focus_get()
        choose(next((v for b, v in buttons if b is focused), choices[0][1]))

    dialog.bind("<Return>", on_return)
    dialog.bind("<KP_Enter>", on_return)
    dialog.bind("<Escape>", lambda _event: choose(choices[-1][1]))
    dialog.protocol("WM_DELETE_WINDOW", lambda: choose(choices[-1][1]))
    buttons[0][0].focus_set()

    def grab() -> None:
        # Modal: el grab solo se puede tomar con el dialogo ya a la vista.
        # No se espera con wait_visibility, que no vuelve nunca si el gestor
        # de ventanas no lo muestra.
        if not dialog.winfo_exists():
            return
        try:
            dialog.grab_set()
        except tk.TclError:
            dialog.after(50, grab)

    dialog.after_idle(grab)
    # Si se cierra la ventana principal, el dialogo se cierra con ella y
    # queda la ultima opcion (cancelar).
    parent.wait_window(dialog)
    return result[0]


class Toggle:
    """Un "Ver detalle" desplegable: el boton va en la fila `row` del grid de
    `parent` y el texto, cerrado al principio, en la siguiente.

    `replaces` se oculta mientras el detalle esta abierto, para dejarle lugar
    en una pantalla chica.
    """

    def __init__(
        self,
        parent: tk.Misc,
        widget: tk.Widget,
        row: int,
        replaces: tk.Widget | None = None,
        style: str = "Link.TButton",
    ) -> None:
        self.widget = widget
        self.replaces = replaces
        self.open = False
        self.button = ttk.Button(
            parent, style=style, command=self.flip, text=self._label()
        )
        self.button.grid(row=row, column=0, sticky="w", pady=(4, 0))
        widget.grid(row=row + 1, column=0, sticky="nsew", pady=(4, 0))
        widget.grid_remove()

    def _label(self) -> str:
        return "▾ Ocultar detalle" if self.open else "▸ Ver detalle"

    def flip(self) -> None:
        self.open = not self.open
        self.button.configure(text=self._label())
        if self.open:
            self.widget.grid()
            if self.replaces is not None:
                self.replaces.grid_remove()
        else:
            self.widget.grid_remove()
            if self.replaces is not None:
                self.replaces.grid()

    def show(self, visible: bool) -> None:
        """Muestra u oculta el boton (y el texto, si estaba abierto)."""
        if visible:
            self.button.grid()
            if self.open:
                self.widget.grid()
        else:
            self.button.grid_remove()
            self.widget.grid_remove()


class LauncherApp:
    def __init__(self, root: tk.Tk, profile: Profile, runner: Runner) -> None:
        self.root = root
        self.profile = profile
        self.runner = runner
        self.messages: queue.Queue[tuple[object, ...]] = queue.Queue()
        self.status: StackStatus | None = None
        self.reactor: ReactorStatus | None = None
        self.running: Action | None = None
        self.progress: OperationProgress | None = None
        self.refreshing = False
        # Cambia al empezar y al terminar cada operacion: una consulta que
        # empezo antes vuelve con un estado viejo y se descarta.
        self.generation = 0
        self._detail_lines_shown = 0
        self._step_rows: list[tuple[tk.Label, ttk.Label, ttk.Label]] = []

        self._build()
        self._render()
        # El alto lo da el contenido: crece al aparecer el progreso o un aviso.
        root.update_idletasks()
        root.minsize(max(MIN_WIDTH, root.winfo_reqwidth()), 1)
        self.refresh()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(POLL_MS, self._poll)
        root.after(REFRESH_MS, self._tick)

    # Construccion

    def _build(self) -> None:
        root = self.root
        root.title(f"{APP_TITLE} · {self.profile.name}")
        style = ttk.Style(root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        self.bg = style.lookup("TFrame", "background") or root.cget("background")
        root.configure(background=self.bg)

        base = tkfont.nametofont("TkDefaultFont")
        self.font_title = base.copy()
        self.font_title.configure(size=base.cget("size") + 6, weight="bold")
        self.font_bold = base.copy()
        self.font_bold.configure(weight="bold")
        self.font_mono = tkfont.nametofont("TkFixedFont")

        style.configure("Muted.TLabel", foreground=Tone.NEUTRAL.color)
        style.configure("Primary.TButton", font=self.font_bold, padding=(14, 4))
        style.configure("TButton", padding=(14, 4))
        style.configure(
            "Link.TButton",
            relief="flat",
            borderwidth=0,
            padding=(0, 2),
            foreground=Tone.WORKING.color,
            background=self.bg,
        )
        style.map("Link.TButton", background=[("active", self.bg)])
        # El del banner toma el fondo del estado (ver _render_banner).
        style.configure("Banner.Link.TButton")
        self.style = style

        # Sin encabezado: el titulo esta en la barra de la ventana. Todo tiene
        # que entrar, con el detalle abierto, en una pantalla de 768 px de alto.
        main = ttk.Frame(root, padding=(14, 12))
        main.pack(fill="both", expand=True)

        # Estado general: texto, simbolo y color, sobre un fondo del mismo tono.
        self.banner = tk.Frame(main, highlightthickness=0)
        self.banner.pack(fill="x")
        self.banner_bar = tk.Frame(self.banner, width=6)
        self.banner_bar.pack(side="left", fill="y")
        self.banner_body = tk.Frame(self.banner, padx=12, pady=8)
        self.banner_body.pack(side="left", fill="both", expand=True)
        self.banner_body.columnconfigure(0, weight=1)
        self.title_label = tk.Label(
            self.banner_body, font=self.font_title, anchor="w", justify="left"
        )
        self.title_label.grid(row=0, column=0, sticky="ew")
        self.profile_label = tk.Label(
            self.banner_body, text=f"Perfil: {self.profile.name}", anchor="ne"
        )
        self.profile_label.grid(row=0, column=1, sticky="ne")
        self.message_label = tk.Label(
            self.banner_body, anchor="w", justify="left", wraplength=WRAP
        )
        self.message_label.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 0))
        self.notes_label = tk.Label(
            self.banner_body, anchor="w", justify="left", wraplength=WRAP
        )
        self.notes_label.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self.status_detail = self._detail_text(self.banner_body, height=8)
        self.status_toggle = Toggle(
            self.banner_body, self.status_detail, row=3, style="Banner.Link.TButton"
        )

        # Servicios y, al lado, el reactor simulado: uno debajo del otro no
        # entran, con el progreso y su detalle abiertos, en una pantalla de
        # 768 px de alto.
        middle = ttk.Frame(main)
        middle.pack(fill="x", pady=(10, 0))
        middle.columnconfigure(0, weight=1, uniform="middle")
        services = ttk.LabelFrame(middle, text="Servicios", padding=(12, 2, 12, 6))
        services.grid(row=0, column=0, sticky="nsew")
        services.columnconfigure(0, weight=1)
        self.service_labels: list[tuple[ttk.Label, tk.Label]] = []
        for row, service in enumerate(self.profile.services):
            name = ttk.Label(services, text=service.display_name)
            name.grid(row=row, column=0, sticky="w")
            state = tk.Label(services, background=self.bg, anchor="e")
            state.grid(row=row, column=1, sticky="e")
            self.service_labels.append((name, state))

        self.reactor_frame: ttk.LabelFrame | None = None
        if self.profile.simulated_fpga:
            middle.columnconfigure(1, weight=1, uniform="middle")
            self._build_reactor(middle)

        # Botones.
        buttons = ttk.Frame(main)
        buttons.pack(fill="x", pady=(10, 0))
        self.action_buttons = [
            ttk.Button(buttons, style="Primary.TButton"),
            ttk.Button(buttons),
        ]
        self.open_button = ttk.Button(
            buttons, text=OPEN_LABEL, command=self.open_sse, style="Primary.TButton"
        )
        self.open_button.pack(side="right")

        # Progreso: aparece con la primera operacion.
        self.progress_frame = ttk.LabelFrame(
            main, text="Progreso", padding=(12, 2, 12, 6)
        )
        self.progress_frame.columnconfigure(0, weight=1)
        self.progress_frame.rowconfigure(4, weight=1)
        self.progress_title = tk.Label(
            self.progress_frame,
            font=self.font_bold,
            anchor="w",
            justify="left",
            background=self.bg,
            wraplength=WRAP,
        )
        self.progress_title.grid(row=0, column=0, sticky="ew")
        self.progress_message = tk.Label(
            self.progress_frame,
            anchor="w",
            justify="left",
            background=self.bg,
            wraplength=WRAP,
        )
        self.progress_message.grid(row=1, column=0, sticky="ew", pady=(2, 0))
        self.progress_steps = ttk.Frame(self.progress_frame)
        self.progress_steps.grid(row=2, column=0, sticky="ew", pady=(4, 0))
        self.progress_steps.columnconfigure(1, weight=1)
        self.progress_detail = self._detail_text(self.progress_frame, height=10)
        # Con el detalle abierto no se ven los pasos: en una pantalla de 768 px
        # no entran los dos, y el detalle ya dice cada paso y como termino.
        self.progress_toggle = Toggle(
            self.progress_frame,
            self.progress_detail,
            row=3,
            replaces=self.progress_steps,
        )

    def _build_reactor(self, parent: ttk.Frame) -> None:
        """La seccion del reactor simulado, al lado de los servicios. Dice a la
        vista que es una simulacion: nadie tiene que creer que esta encendiendo
        el RA-0."""
        frame = ttk.LabelFrame(parent, text=REACTOR_TITLE, padding=(12, 2, 12, 6))
        frame.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        frame.columnconfigure(0, weight=1)
        self.reactor_frame = frame
        wrap = REACTOR_WRAP

        ttk.Label(
            frame, text=REACTOR_NOTICE, style="Muted.TLabel", wraplength=wrap
        ).grid(row=0, column=0, sticky="w")
        state_row = ttk.Frame(frame)
        state_row.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        self.reactor_state = tk.Label(
            state_row, font=self.font_bold, anchor="nw", background=self.bg
        )
        self.reactor_state.pack(side="left", anchor="n")
        # Al lado del estado: el mensaje o, encendido, el ensayo y el operador.
        self.reactor_message = ttk.Label(state_row, wraplength=wrap - 90, justify="left")
        self.reactor_message.pack(side="left", anchor="n", padx=(8, 0))

        self.reactor_fields = ttk.Frame(frame)
        self.reactor_fields.grid(row=2, column=0, sticky="ew", pady=(4, 0))
        self.reactor_fields.columnconfigure(1, weight=1)
        self.name_var = tk.StringVar(frame)
        self.operator_var = tk.StringVar(frame)
        self.reactor_entries: list[ttk.Entry] = []
        for row, (label, var) in enumerate(
            ((NAME_LABEL, self.name_var), (OPERATOR_LABEL, self.operator_var))
        ):
            ttk.Label(self.reactor_fields, text=label).grid(
                row=row, column=0, sticky="w", padx=(0, 6), pady=1
            )
            entry = ttk.Entry(self.reactor_fields, textvariable=var, width=12)
            entry.grid(row=row, column=1, sticky="ew", pady=1)
            self.reactor_entries.append(entry)

        buttons = ttk.Frame(frame)
        buttons.grid(row=3, column=0, sticky="ew", pady=(6, 0))
        self.reactor_button = ttk.Button(buttons)
        self.reactor_button.pack(side="left", padx=(0, 6))
        self.realtime_button = ttk.Button(
            buttons, text=REALTIME_LABEL, command=self.open_realtime
        )
        self.realtime_button.pack(side="left")

        self.reactor_detail = self._detail_text(frame, height=4)
        self.reactor_toggle = Toggle(frame, self.reactor_detail, row=4)

    def _detail_text(self, parent: tk.Misc, *, height: int) -> ScrolledText:
        # Ancho minimo: lo da el resto de la ventana, y las lineas largas se
        # cortan en lugar de ensancharla.
        text = ScrolledText(
            parent,
            height=height,
            width=20,
            wrap="char",
            font=self.font_mono,
            relief="flat",
            borderwidth=1,
            background="#ffffff",
        )
        text.configure(state="disabled")
        return text

    # Dibujo

    def _render(self) -> None:
        view = window_view(self.profile, self.status, self.running)
        self._render_banner(view)
        for (_, label), row in zip(self.service_labels, view.services):
            label.configure(text=f"{row.symbol} {row.state}", foreground=row.tone.color)
        self._render_buttons(view)
        reactor = reactor_view(self.profile, self.status, self.reactor, self.running)
        if reactor is not None:
            self._render_reactor(reactor)
        self._render_progress()

    def _render_banner(self, view: WindowView) -> None:
        tone = view.tone
        self.banner.configure(background=tone.background)
        self.banner_bar.configure(background=tone.color)
        self.banner_body.configure(background=tone.background)
        self.profile_label.configure(
            foreground=Tone.NEUTRAL.color, background=tone.background
        )
        self.style.configure("Banner.Link.TButton", background=tone.background)
        self.style.map("Banner.Link.TButton", background=[("active", tone.background)])
        self.title_label.configure(
            text=f"{view.symbol} {view.title}",
            foreground=tone.color,
            background=tone.background,
        )
        self.message_label.configure(text=view.message, background=tone.background)
        _show(self.message_label, bool(view.message))
        self.notes_label.configure(
            text="\n".join(f"• {note}" for note in view.notes),
            background=tone.background,
        )
        _show(self.notes_label, bool(view.notes))
        self._set_text(self.status_detail, view.detail)
        self.status_toggle.show(bool(view.detail))

    def _render_buttons(self, view: WindowView) -> None:
        for button in self.action_buttons:
            button.pack_forget()
        for button, action in zip(self.action_buttons, view.actions):
            button.configure(
                text=action.label,
                command=lambda action=action: self.request(action),
                state="normal" if view.actions_enabled else "disabled",
            )
            button.pack(side="left", padx=(0, 8))
        self.open_button.configure(state="normal" if view.open_enabled else "disabled")

    def _render_reactor(self, view: ReactorView) -> None:
        self.reactor_state.configure(
            text=f"{view.symbol} {view.state}", foreground=view.tone.color
        )
        self.reactor_message.configure(text="\n".join(view.info) or view.message)
        _show(self.reactor_fields, view.fields_visible)
        state = "normal" if view.action_enabled else "disabled"
        for entry in self.reactor_entries:
            entry.configure(state=state)
        self.reactor_button.configure(
            text=view.action.label,
            command=lambda action=view.action: self.request(action),
            state=state,
        )
        if view.realtime_visible:
            self.realtime_button.pack(side="left")
        else:
            self.realtime_button.pack_forget()
        self._set_text(self.reactor_detail, view.detail)
        self.reactor_toggle.show(bool(view.detail))

    def _render_progress(self) -> None:
        progress = self.progress
        if progress is None:
            return
        title, message, tone = progress.summary
        self.progress_title.configure(text=title, foreground=tone.color)
        self.progress_message.configure(text=message, foreground=tone.color)
        _show(self.progress_message, bool(message))

        for (mark, title_label, note), row in zip(self._step_rows, progress.steps):
            state = row.state
            mark.configure(text=state.symbol, foreground=state.tone.color)
            pending = state is StepState.PENDING
            title_label.configure(style="Muted.TLabel" if pending else "TLabel")
            note.configure(text=row.note or ("" if pending else state.label))

        new_lines = progress.detail_lines[self._detail_lines_shown :]
        if new_lines:
            self._append_text(self.progress_detail, new_lines)
            self._detail_lines_shown = len(progress.detail_lines)

    def _reset_progress(self, progress: OperationProgress) -> None:
        for widgets in self._step_rows:
            for widget in widgets:
                widget.destroy()
        self._step_rows = []
        for row, step in enumerate(progress.steps):
            mark = tk.Label(
                self.progress_steps, width=2, background=self.bg, font=self.font_bold
            )
            mark.grid(row=row, column=0, sticky="w")
            title = ttk.Label(self.progress_steps, text=step.title)
            title.grid(row=row, column=1, sticky="w")
            note = ttk.Label(self.progress_steps, style="Muted.TLabel")
            note.grid(row=row, column=2, sticky="e", padx=(12, 0))
            self._step_rows.append((mark, title, note))
        self._set_text(self.progress_detail, "")
        self._detail_lines_shown = 0
        if not self.progress_frame.winfo_ismapped():
            self.progress_frame.pack(fill="both", expand=True, pady=(10, 0))

    @staticmethod
    def _set_text(widget: ScrolledText, text: str) -> None:
        if widget.get("1.0", "end-1c") == text:
            return
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("end", text)
        widget.configure(state="disabled")

    @staticmethod
    def _append_text(widget: ScrolledText, lines: Sequence[str]) -> None:
        # Sigue el final solo si ya se estaba viendo el final.
        at_end = widget.yview()[1] >= 0.999
        widget.configure(state="normal")
        if widget.index("end-1c") != "1.0":
            widget.insert("end", "\n")
        widget.insert("end", "\n".join(lines))
        widget.configure(state="disabled")
        if at_end:
            widget.see("end")

    # Consultas y operaciones (en otros hilos)

    def refresh(self) -> None:
        """Consulta el estado en otro hilo, si no hay otra consulta ni una
        operacion en curso."""
        if self.refreshing or self.running is not None:
            return
        self.refreshing = True
        generation = self.generation
        threading.Thread(
            target=self._query, args=(generation,), name="estado", daemon=True
        ).start()

    def _query(self, generation: int) -> None:
        try:
            status = get_status(self.profile, self.runner)
        except Exception:  # noqa: BLE001 - se muestra en "Ver detalle"
            status = _unknown_status(self.profile, traceback.format_exc())
        reactor = query_reactor(self.profile, self.runner, status)
        self.messages.put(("status", generation, status, reactor))

    def _tick(self) -> None:
        # Primero se programa la siguiente: un error no corta el ciclo.
        self.root.after(REFRESH_MS, self._tick)
        self.refresh()

    def request(self, action: Action) -> None:
        """Lo que hace un boton. "Bajar" con el reactor simulado encendido
        pregunta antes si apagarlo."""
        if self.running is not None:
            return
        if action is Action.DOWN and down_needs_confirmation(self.reactor):
            choice = ask_down(self.root)
            if choice is None:
                return
            action = choice
        self.start(action)

    def start(self, action: Action) -> None:
        if self.running is not None:
            return
        name = operator = ""
        if action is Action.FPGA_START and self.reactor_frame is not None:
            name, operator = self.name_var.get(), self.operator_var.get()
        self.running = action
        self.generation += 1
        self.progress = OperationProgress(action)
        self._reset_progress(self.progress)
        self._render()
        threading.Thread(
            target=self._operate,
            args=(action, name, operator),
            name="operacion",
            daemon=True,
        ).start()

    def _operate(self, action: Action, name: str = "", operator: str = "") -> None:
        stack = Stack(self.profile, self.runner)

        def progress(event: Event) -> None:
            self.messages.put(("event", event))

        try:
            if action is Action.UP:
                outcome = stack.up(progress)
            elif action is Action.DOWN:
                outcome = stack.down(progress)
            else:
                reactor = SimulatedReactor(self.profile, self.runner)
                if action is Action.FPGA_START:
                    outcome = reactor.start(progress, name=name, operator=operator)
                elif action is Action.FPGA_STOP:
                    outcome = reactor.stop(progress)
                else:
                    outcome = stop_and_down(reactor, stack, progress)
        except Exception:  # noqa: BLE001 - se muestra en "Ver detalle"
            self.messages.put(("crash", traceback.format_exc()))
            return
        self.messages.put(("outcome", outcome))

    def _poll(self) -> None:
        """Atiende lo que mandaron los otros hilos y vuelve a dibujar una vez."""
        # Primero se programa la siguiente: si algo falla aca, la ventana
        # sigue atendiendo a los hilos (y no queda con los botones
        # deshabilitados para siempre). El error lo imprime tkinter.
        self.root.after(POLL_MS, self._poll)
        changed = False
        try:
            while True:
                try:
                    message = self.messages.get_nowait()
                except queue.Empty:
                    break
                changed = True
                self._handle(message)
        finally:
            if changed:
                self._render()

    def _handle(self, message: tuple[object, ...]) -> None:
        kind = message[0]
        if kind == "status":
            _, generation, status, reactor = message
            self.refreshing = False
            if generation == self.generation and self.running is None:
                assert isinstance(status, StackStatus)
                assert reactor is None or isinstance(reactor, ReactorStatus)
                self.status = status
                self.reactor = reactor
            elif self.running is None:
                # Empezo antes de la ultima operacion: se consulta de nuevo.
                self.refresh()
        elif kind == "event" and self.progress is not None:
            event = message[1]
            assert isinstance(event, Event)
            self.progress.apply(event)
        elif kind in ("outcome", "crash") and self.progress is not None:
            if kind == "outcome":
                outcome = message[1]
                assert isinstance(outcome, Outcome)
                self.progress.finish(outcome)
            else:
                self.progress.crash(str(message[1]))
            self.running = None
            self.generation += 1
            # El estado de antes de la operacion ya no vale: hasta la proxima
            # consulta se ve "Consultando…" y los botones quedan deshabilitados.
            self.status = None
            self.reactor = None
            self.refresh()

    # Botones y cierre

    def open_sse(self) -> None:
        url = window_view(self.profile, self.status).url
        if not webbrowser.open(url):
            messagebox.showinfo(
                APP_TITLE,
                f"No se pudo abrir el navegador. Abra esta dirección: {url}",
                parent=self.root,
            )

    def open_realtime(self) -> None:
        view = reactor_view(self.profile, self.status, self.reactor)
        if view is None:
            return
        if not webbrowser.open(view.realtime_url):
            messagebox.showinfo(
                APP_TITLE,
                f"No se pudo abrir el navegador. Abra esta dirección: {view.realtime_url}",
                parent=self.root,
            )

    def close(self) -> None:
        if self.running is not None:
            if not messagebox.askyesno(
                "Hay una operación en curso",
                f"{closing_warning(self.running)}\n\n¿Cerrar igual?",
                icon="warning",
                default="no",
                parent=self.root,
            ):
                return
        # El stack queda como este; los hilos terminan con el proceso.
        self.root.destroy()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sse-launcher", description=APP_TITLE)
    parser.add_argument(
        "--profile",
        choices=sorted(PROFILES),
        default=DEFAULT_PROFILE.key,
        help=f"stack a manejar (por defecto: {DEFAULT_PROFILE.key})",
    )
    args = parser.parse_args(argv)

    try:
        root = tk.Tk(className=WINDOW_CLASS)
    except tk.TclError as exc:
        parser.exit(1, f"No se pudo abrir la ventana: {exc}\n")

    try:
        lock = acquire_lock(lock_path())
    except AlreadyRunning:
        root.withdraw()
        messagebox.showinfo(
            APP_TITLE,
            "El lanzador del SSE ya está abierto. Búsquelo entre las ventanas "
            "abiertas.",
            parent=root,
        )
        root.destroy()
        return 1

    try:
        LauncherApp(root, PROFILES[args.profile], SubprocessRunner())
        root.mainloop()
    finally:
        if lock is not None:
            lock.close()
    return 0
