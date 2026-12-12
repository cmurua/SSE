"""La ventana: una sola a la vez y como atiende a los hilos.

Que muestra en cada estado lo decide view_model.py, que tiene sus propios
tests. Aca se prueba el resto con un Tk de verdad, sin mainloop: los
mensajes de los hilos se entregan a mano. Sin pantalla, se saltean.
"""

from __future__ import annotations

import dataclasses
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:
    import tkinter as tk

    from sse_launcher import app
except ImportError:  # sin tkinter (python3-tk)
    app = None  # type: ignore[assignment]

from sse_launcher.fpga import STACK_DOWN_MESSAGE, ReactorState, ReactorStatus
from sse_launcher.profiles import DEVELOPMENT
from sse_launcher.stack import DOWN, Event, EventKind, Outcome
from sse_launcher.status import StackState, get_status
from sse_launcher.view_model import Action

from .support import RepoDir, docker_runner, fixture

ON = ReactorStatus(ReactorState.ON, name="Práctica")
OFF = ReactorStatus(ReactorState.OFF)


@unittest.skipIf(app is None, "falta tkinter")
class LockTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def test_el_lock_va_en_xdg_runtime_dir(self) -> None:
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(self.dir)}):
            self.assertEqual(app.lock_path(), self.dir / app.LOCK_NAME)

    def test_sin_xdg_runtime_dir_va_en_el_temporal_con_el_uid(self) -> None:
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": ""}):
            path = app.lock_path()
        self.assertEqual(path.parent, Path(tempfile.gettempdir()))
        self.assertIn(str(os.getuid()), path.name)

    def test_una_segunda_ventana_no_consigue_el_lock(self) -> None:
        path = self.dir / app.LOCK_NAME
        first = app.acquire_lock(path)
        self.assertIsNotNone(first)
        with self.assertRaises(app.AlreadyRunning):
            app.acquire_lock(path)
        first.close()
        # Al cerrarse la primera, se puede abrir otra.
        second = app.acquire_lock(path)
        self.assertIsNotNone(second)
        second.close()

    def test_si_no_se_puede_abrir_el_archivo_abre_sin_lock(self) -> None:
        self.assertIsNone(app.acquire_lock(self.dir / "no-existe" / app.LOCK_NAME))


def _tk_or_skip() -> "tk.Tk":
    if app is None:
        raise unittest.SkipTest("falta tkinter")
    try:
        root = tk.Tk(className=app.WINDOW_CLASS)
    except tk.TclError as exc:
        raise unittest.SkipTest(f"sin pantalla: {exc}") from None
    root.withdraw()
    return root


class LauncherAppTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = _tk_or_skip()
        self.addCleanup(self.root.destroy)
        self.repo = RepoDir(env="FRONTEND_PORT=5173\n")
        self.addCleanup(self.repo.cleanup)
        # Las consultas que lanza la ventana no se ejecutan: se entregan a mano.
        patcher = mock.patch.object(app.LauncherApp, "refresh")
        self.refresh = patcher.start()
        self.addCleanup(patcher.stop)
        self.launcher = app.LauncherApp(
            self.root, DEVELOPMENT, docker_runner(fixture("ps_levantado.jsonl"))
        )

    def status(self, name: str):
        return get_status(
            DEVELOPMENT,
            docker_runner(fixture(name)),
            root=self.repo.path,
            http_probe=lambda url: True,
        )

    def deliver(self, *message: object) -> None:
        self.launcher.messages.put(message)
        self.launcher._poll()

    def button_states(self) -> list[str]:
        buttons = self.launcher.action_buttons + [self.launcher.open_button]
        return [str(b.cget("state")) for b in buttons if b.winfo_manager()]

    def test_antes_de_la_primera_consulta_los_botones_estan_deshabilitados(self) -> None:
        self.assertEqual(set(self.button_states()), {"disabled"})

    def test_muestra_el_estado_que_llega(self) -> None:
        self.deliver("status", 0, self.status("ps_levantado.jsonl"), None)
        self.assertIn("Levantado", self.launcher.title_label.cget("text"))
        self.assertEqual(self.launcher.action_buttons[0].cget("text"), "Bajar")
        self.assertEqual(set(self.button_states()), {"normal"})

    def test_descarta_una_consulta_que_empezo_antes_de_una_operacion(self) -> None:
        self.deliver("status", 0, self.status("ps_levantado.jsonl"), None)
        with mock.patch("threading.Thread"):
            self.launcher.start(Action.DOWN)
        self.assertEqual(set(self.button_states()), {"disabled"})
        # Llega una consulta de antes: no cambia nada mientras dura.
        self.deliver("status", 0, self.status("ps_abajo.jsonl"), None)
        self.assertIn("Bajando", self.launcher.title_label.cget("text"))
        self.assertFalse(self.launcher.refreshing)

        self.refresh.reset_mock()
        self.deliver("event", Event(DOWN, EventKind.STARTED))
        self.deliver("event", Event(DOWN, EventKind.DONE))
        self.deliver("outcome", Outcome(True, "http://localhost:5173"))
        # Al terminar no muestra el estado de antes: consulta de nuevo.
        self.assertIsNone(self.launcher.running)
        self.assertIsNone(self.launcher.status)
        self.assertIn("Consultando", self.launcher.title_label.cget("text"))
        self.assertEqual(set(self.button_states()), {"disabled"})
        self.refresh.assert_called()
        self.assertIn("datos se conservan", self.launcher.progress_title.cget("text"))

        # Una consulta vieja que llega despues tambien se descarta y se repite.
        self.refresh.reset_mock()
        self.deliver("status", 1, self.status("ps_levantado.jsonl"), None)
        self.assertIsNone(self.launcher.status)
        self.refresh.assert_called_once()
        generation = self.launcher.generation
        self.deliver("status", generation, self.status("ps_abajo.jsonl"), None)
        self.assertIn("Abajo", self.launcher.title_label.cget("text"))

    def test_un_error_inesperado_de_la_operacion_rehabilita_la_ventana(self) -> None:
        self.deliver("status", 0, self.status("ps_abajo.jsonl"), None)
        with mock.patch("threading.Thread"):
            self.launcher.start(Action.UP)
        self.deliver("crash", "Traceback...\nRuntimeError: boom\n")
        self.assertIsNone(self.launcher.running)
        self.assertIn("No se pudo levantar", self.launcher.progress_title.cget("text"))
        self.assertIn("inesperado", self.launcher.progress_message.cget("text"))

    def test_un_error_al_atender_un_mensaje_no_corta_el_ciclo(self) -> None:
        before = len(self.root.tk.splitlist(self.root.tk.call("after", "info")))
        with mock.patch.object(self.launcher, "_handle", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.deliver("status", 0, self.status("ps_abajo.jsonl"), None)
        after = len(self.root.tk.splitlist(self.root.tk.call("after", "info")))
        self.assertEqual(after, before + 1)

    def test_el_detalle_abierto_reemplaza_la_lista_de_pasos(self) -> None:
        with mock.patch("threading.Thread"):
            self.launcher.start(Action.UP)
        self.root.update_idletasks()
        steps, detail = self.launcher.progress_steps, self.launcher.progress_detail
        self.assertTrue(steps.grid_info())
        self.assertFalse(detail.grid_info())
        self.launcher.progress_toggle.button.invoke()
        self.assertFalse(steps.grid_info())
        self.assertTrue(detail.grid_info())
        self.launcher.progress_toggle.button.invoke()
        self.assertTrue(steps.grid_info())
        self.assertFalse(detail.grid_info())

    def test_cerrar_sin_operacion_no_pregunta(self) -> None:
        with mock.patch.object(app.messagebox, "askyesno") as ask, mock.patch.object(
            self.root, "destroy"
        ) as destroy:
            self.launcher.close()
        ask.assert_not_called()
        destroy.assert_called_once()

    def test_cerrar_con_una_operacion_en_curso_pide_confirmacion(self) -> None:
        with mock.patch("threading.Thread"):
            self.launcher.start(Action.UP)
        for answer, closes in ((False, False), (True, True)):
            with self.subTest(answer=answer), mock.patch.object(
                app.messagebox, "askyesno", return_value=answer
            ) as ask, mock.patch.object(self.root, "destroy") as destroy:
                self.launcher.close()
            self.assertEqual(ask.call_args.kwargs["default"], "no")
            self.assertIn("«Levantar» completa", ask.call_args.args[1])
            self.assertEqual(destroy.called, closes)

    def test_abrir_sse_abre_la_url_del_perfil(self) -> None:
        self.deliver("status", 0, self.status("ps_levantado.jsonl"), None)
        with mock.patch.object(app.webbrowser, "open", return_value=True) as open_:
            self.launcher.open_button.invoke()
        open_.assert_called_once_with("http://localhost:5173")

    def started(self) -> tuple[object, ...] | None:
        """Los argumentos del hilo de la operacion que se lanzo, si hubo."""
        return None if self.launcher.running is None else self.thread.call_args.kwargs["args"]

    def press(self, button) -> None:
        with mock.patch("threading.Thread") as thread:
            self.thread = thread
            button.invoke()

    def test_la_seccion_del_reactor_muestra_su_estado(self) -> None:
        self.deliver("status", 0, self.status("ps_levantado.jsonl"), ON)
        self.assertIn("Encendido", self.launcher.reactor_state.cget("text"))
        self.assertIn("Práctica", self.launcher.reactor_message.cget("text"))
        self.assertEqual(self.launcher.reactor_button.cget("text"), "Apagar reactor")
        self.assertEqual(str(self.launcher.reactor_button.cget("state")), "normal")
        self.assertTrue(self.launcher.realtime_button.winfo_manager())
        self.assertFalse(self.launcher.reactor_fields.grid_info())

        self.deliver("status", 0, self.status("ps_levantado.jsonl"), OFF)
        self.assertEqual(self.launcher.reactor_button.cget("text"), "Encender reactor")
        self.assertFalse(self.launcher.realtime_button.winfo_manager())
        self.assertTrue(self.launcher.reactor_fields.grid_info())

    def test_con_el_stack_abajo_el_reactor_no_se_puede_usar(self) -> None:
        reactor = app.query_reactor(
            DEVELOPMENT, docker_runner(), self.status("ps_abajo.jsonl")
        )
        self.assertIs(reactor.state, ReactorState.UNKNOWN)
        self.assertEqual(reactor.message, STACK_DOWN_MESSAGE)
        self.deliver("status", 0, self.status("ps_abajo.jsonl"), reactor)
        self.assertIn("Desconocido", self.launcher.reactor_state.cget("text"))
        self.assertEqual(str(self.launcher.reactor_button.cget("state")), "disabled")
        # Los campos no sirven con el stack abajo: no se muestran.
        self.assertFalse(self.launcher.reactor_fields.grid_info())

    def test_con_el_broker_funcionando_lee_el_retenido(self) -> None:
        with mock.patch.object(app, "get_reactor_status", return_value=ON) as read:
            reactor = app.query_reactor(
                DEVELOPMENT, docker_runner(), self.status("ps_levantado.jsonl")
            )
        read.assert_called_once()
        self.assertIs(reactor, ON)

    def test_encender_pasa_el_nombre_y_el_operador(self) -> None:
        self.deliver("status", 0, self.status("ps_levantado.jsonl"), OFF)
        self.launcher.name_var.set("Práctica Reactores I")
        self.launcher.operator_var.set("Dra. Pérez")
        self.press(self.launcher.reactor_button)
        self.assertIs(self.launcher.running, Action.FPGA_START)
        self.assertEqual(
            self.started(),
            (Action.FPGA_START, "Práctica Reactores I", "Dra. Pérez"),
        )

    def test_bajar_con_el_reactor_encendido_pregunta(self) -> None:
        cases = (
            (Action.STOP_AND_DOWN, Action.STOP_AND_DOWN),
            (Action.DOWN, Action.DOWN),
            (None, None),
        )
        for answer, expected in cases:
            with self.subTest(answer=answer):
                self.launcher.running = None
                self.deliver(
                    "status", self.launcher.generation, self.status("ps_levantado.jsonl"), ON
                )
                with mock.patch.object(app, "ask_down", return_value=answer) as ask:
                    self.press(self.launcher.action_buttons[0])
                ask.assert_called_once()
                self.assertIs(self.launcher.running, expected)

    def test_bajar_con_el_reactor_apagado_no_pregunta(self) -> None:
        self.deliver("status", 0, self.status("ps_levantado.jsonl"), OFF)
        with mock.patch.object(app, "ask_down") as ask:
            self.press(self.launcher.action_buttons[0])
        ask.assert_not_called()
        self.assertIs(self.launcher.running, Action.DOWN)

    def test_las_opciones_de_bajar_con_el_reactor_encendido(self) -> None:
        self.assertEqual(
            [label for label, _ in app.DOWN_CHOICES],
            ["Apagar y bajar", "Bajar sin apagar", "Cancelar"],
        )
        self.assertEqual(
            [value for _, value in app.DOWN_CHOICES],
            [Action.STOP_AND_DOWN, Action.DOWN, None],
        )

    def dialogs(self) -> list:
        return [w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)]

    def answer_dialog(self, how, *, keyboard: bool = False) -> object:
        """Abre el dialogo de "Bajar" y lo contesta con `how(dialog)`.

        Tk entrega las teclas solo a una ventana a la vista y con el foco:
        con `keyboard`, la ventana se muestra mientras dura. Si el dialogo
        sigue abierto a los 5 s, se cierra: el test falla en vez de colgarse.
        """
        if keyboard:
            self.root.deiconify()
            self.addCleanup(self.root.withdraw)

        def respond() -> None:
            dialog = self.dialogs()[0]
            if keyboard:
                dialog.update()
                dialog.focus_force()
                dialog.update()
            how(dialog)

        def give_up() -> None:
            for dialog in self.dialogs():
                dialog.destroy()

        self.root.after(100, respond)
        safety = self.root.after(5000, give_up)
        try:
            return app.ask_down(self.root)
        finally:
            self.root.after_cancel(safety)

    @staticmethod
    def buttons(dialog) -> list:
        found, pending = [], [dialog]
        while pending:
            widget = pending.pop(0)
            pending.extend(widget.winfo_children())
            if isinstance(widget, app.ttk.Button):
                found.append(widget)
        return found

    def test_el_dialogo_de_bajar_devuelve_la_opcion_elegida(self) -> None:
        for index, expected in enumerate((Action.STOP_AND_DOWN, Action.DOWN, None)):
            with self.subTest(expected=expected):
                chosen = self.answer_dialog(lambda d, i=index: self.buttons(d)[i].invoke())
                self.assertIs(chosen, expected)

    def test_el_dialogo_de_bajar_empieza_en_apagar_y_bajar(self) -> None:
        def press_enter(dialog) -> None:
            self.assertEqual(self.buttons(dialog)[0].cget("text"), "Apagar y bajar")
            dialog.focus_get().event_generate("<Return>", when="tail")

        chosen = self.answer_dialog(press_enter, keyboard=True)
        self.assertIs(chosen, Action.STOP_AND_DOWN)

    def test_enter_elige_el_boton_con_el_foco(self) -> None:
        def enter_on_second(dialog) -> None:
            second = self.buttons(dialog)[1]
            second.focus_force()
            dialog.update()
            second.event_generate("<Return>", when="tail")

        self.assertIs(self.answer_dialog(enter_on_second, keyboard=True), Action.DOWN)

    def test_escape_o_cerrar_el_dialogo_cancela(self) -> None:
        def press_escape(dialog) -> None:
            dialog.focus_get().event_generate("<Escape>", when="tail")

        self.assertIsNone(self.answer_dialog(press_escape, keyboard=True))
        self.assertIsNone(self.answer_dialog(lambda d: d.destroy()))

    def test_el_dialogo_explica_que_pasa_si_se_baja_encendido(self) -> None:
        self.assertIn("Bajar sin apagar", [label for label, _ in app.DOWN_CHOICES])
        self.assertIn("al volver a levantar el SSE, sigue registrando", app.DOWN_CONFIRM_MESSAGE)

    def test_ver_tiempo_real_abre_la_pagina(self) -> None:
        self.deliver("status", 0, self.status("ps_levantado.jsonl"), ON)
        with mock.patch.object(app.webbrowser, "open", return_value=True) as open_:
            self.launcher.realtime_button.invoke()
        open_.assert_called_once_with("http://localhost:5173/realtime")

    def test_si_no_hay_navegador_muestra_la_url(self) -> None:
        self.deliver("status", 0, self.status("ps_levantado.jsonl"), None)
        with mock.patch.object(app.webbrowser, "open", return_value=False), mock.patch.object(
            app.messagebox, "showinfo"
        ) as info:
            self.launcher.open_sse()
        self.assertIn("http://localhost:5173", info.call_args.args[1])


class WithoutSimulatedFpgaTest(unittest.TestCase):
    def test_la_seccion_del_reactor_no_existe(self) -> None:
        root = _tk_or_skip()
        self.addCleanup(root.destroy)
        profile = dataclasses.replace(DEVELOPMENT, simulated_fpga=False)
        with mock.patch.object(app.LauncherApp, "refresh"):
            launcher = app.LauncherApp(root, profile, docker_runner())
        self.assertIsNone(launcher.reactor_frame)
        self.assertFalse(hasattr(launcher, "reactor_button"))
        status = get_status(profile, docker_runner(fixture("ps_levantado.jsonl")))
        self.assertIsNone(app.query_reactor(profile, docker_runner(), status))


if __name__ == "__main__":
    unittest.main()
