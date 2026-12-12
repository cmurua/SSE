"""La ventana: una sola a la vez y como atiende a los hilos.

Que muestra en cada estado lo decide view_model.py, que tiene sus propios
tests. Aca se prueba el resto con un Tk de verdad, sin mainloop: los
mensajes de los hilos se entregan a mano. Sin pantalla, se saltean.
"""

from __future__ import annotations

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

from sse_launcher.profiles import DEVELOPMENT
from sse_launcher.stack import DOWN, Event, EventKind, Outcome
from sse_launcher.status import StackState, get_status
from sse_launcher.view_model import Action

from .support import RepoDir, docker_runner, fixture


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
        self.deliver("status", 0, self.status("ps_levantado.jsonl"))
        self.assertIn("Levantado", self.launcher.title_label.cget("text"))
        self.assertEqual(self.launcher.action_buttons[0].cget("text"), "Bajar")
        self.assertEqual(set(self.button_states()), {"normal"})

    def test_descarta_una_consulta_que_empezo_antes_de_una_operacion(self) -> None:
        self.deliver("status", 0, self.status("ps_levantado.jsonl"))
        with mock.patch("threading.Thread"):
            self.launcher.start(Action.DOWN)
        self.assertEqual(set(self.button_states()), {"disabled"})
        # Llega una consulta de antes: no cambia nada mientras dura.
        self.deliver("status", 0, self.status("ps_abajo.jsonl"))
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
        self.deliver("status", 1, self.status("ps_levantado.jsonl"))
        self.assertIsNone(self.launcher.status)
        self.refresh.assert_called_once()
        generation = self.launcher.generation
        self.deliver("status", generation, self.status("ps_abajo.jsonl"))
        self.assertIn("Abajo", self.launcher.title_label.cget("text"))

    def test_un_error_inesperado_de_la_operacion_rehabilita_la_ventana(self) -> None:
        self.deliver("status", 0, self.status("ps_abajo.jsonl"))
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
                self.deliver("status", 0, self.status("ps_abajo.jsonl"))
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
        self.deliver("status", 0, self.status("ps_levantado.jsonl"))
        with mock.patch.object(app.webbrowser, "open", return_value=True) as open_:
            self.launcher.open_button.invoke()
        open_.assert_called_once_with("http://localhost:5173")

    def test_si_no_hay_navegador_muestra_la_url(self) -> None:
        self.deliver("status", 0, self.status("ps_levantado.jsonl"))
        with mock.patch.object(app.webbrowser, "open", return_value=False), mock.patch.object(
            app.messagebox, "showinfo"
        ) as info:
            self.launcher.open_sse()
        self.assertIn("http://localhost:5173", info.call_args.args[1])


if __name__ == "__main__":
    unittest.main()
