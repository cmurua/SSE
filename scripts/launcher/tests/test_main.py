from __future__ import annotations

import contextlib
import dataclasses
import io
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from sse_launcher import __main__ as cli
from sse_launcher.fpga import ReactorState, ReactorStatus
from sse_launcher.profiles import DEVELOPMENT
from sse_launcher.stack import (
    CONTAINERS,
    ErrorKind,
    Event,
    EventKind,
    Outcome,
    StackError,
)
from sse_launcher.status import StackState, get_status

from .support import DAEMON_DOWN, RepoDir, docker_runner, fixture


class FormatStatusTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = RepoDir(env="FRONTEND_PORT=5173\n")
        self.addCleanup(self.repo.cleanup)

    def text(self, runner, **kwargs) -> str:
        status = get_status(
            DEVELOPMENT, runner, root=self.repo.path, http_probe=lambda url: True
        )
        return cli.format_status(status, **kwargs)

    def test_levantado_muestra_la_url_y_cada_servicio(self) -> None:
        text = self.text(docker_runner(fixture("ps_levantado.jsonl")))
        self.assertTrue(
            text.startswith("SSE (desarrollo): Levantado\n  http://localhost:5173\n")
        )
        for service in DEVELOPMENT.services:
            self.assertRegex(
                text, rf"\n  {re.escape(service.display_name)} +Funcionando"
            )

    def test_parcial(self) -> None:
        text = self.text(docker_runner(fixture("ps_parcial.jsonl")))
        self.assertTrue(text.startswith("SSE (desarrollo): Parcial\n"))
        self.assertRegex(text, r"Interfaz web \(frontend\) +Detenido")
        self.assertNotIn("http://", text)

    def test_detalle(self) -> None:
        text = self.text(docker_runner(fixture("ps_parcial.jsonl")), detail=True)
        self.assertIn("Exited (143) 1 second ago", text)

    def test_docker_no_disponible_da_el_mensaje_del_requisito(self) -> None:
        text = self.text(docker_runner(daemon=(1, "", DAEMON_DOWN)))
        self.assertEqual(
            text,
            "SSE (desarrollo): Docker no disponible\n\n  ✗ Docker está apagado o no responde.",
        )
        self.assertIn(
            "failed to connect",
            self.text(docker_runner(daemon=(1, "", DAEMON_DOWN)), detail=True),
        )


LAUNCHER_DIR = Path(__file__).resolve().parents[1]


class MainTest(unittest.TestCase):
    def test_terminal_sin_utf8_no_corta_la_salida(self) -> None:
        # Sin docker en el PATH el resultado no depende de la maquina.
        env = dict(
            os.environ,
            PATH="/nonexistent",
            PYTHONIOENCODING="ascii",
            PYTHONDONTWRITEBYTECODE="1",
        )
        result = subprocess.run(
            [sys.executable, "-m", "sse_launcher", "status"],
            cwd=LAUNCHER_DIR,
            env=env,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(b"Docker no est? instalado", result.stdout)

    def run_main(self, runner, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        with (
            mock.patch.object(cli, "SubprocessRunner", return_value=runner),
            contextlib.redirect_stdout(out),
        ):
            code = cli.main(["status", *args])
        return code, out.getvalue()

    def test_status(self) -> None:
        with mock.patch("sse_launcher.status.http_responds", return_value=True):
            code, out = self.run_main(docker_runner(fixture("ps_levantado.jsonl")))
        self.assertEqual(code, 0)
        self.assertIn(StackState.UP.label, out)

    def test_status_sin_docker_sale_con_1(self) -> None:
        code, out = self.run_main(docker_runner(daemon=(1, "", DAEMON_DOWN)))
        self.assertEqual(code, 1)
        self.assertIn("Docker no disponible", out)


class FakeStack:
    """Reemplaza a Stack: emite eventos fijos y devuelve un resultado fijo."""

    instances: list[FakeStack] = []

    def __init__(self, profile, runner) -> None:
        self.calls: list[tuple[str, dict]] = []
        FakeStack.instances.append(self)

    def _emit(self, progress, outcome: Outcome) -> Outcome:
        progress(Event(CONTAINERS, EventKind.STARTED))
        progress(Event(CONTAINERS, EventKind.OUTPUT, "Container sse-ra0-db-1 Started"))
        if outcome.ok:
            progress(Event(CONTAINERS, EventKind.DONE, ""))
        else:
            progress(Event(CONTAINERS, EventKind.FAILED, outcome.error.message))
        return outcome

    def up(self, progress, *, build: bool = False) -> Outcome:
        self.calls.append(("up", {"build": build}))
        return self._emit(progress, self.outcome)

    def down(self, progress) -> Outcome:
        self.calls.append(("down", {}))
        return self._emit(progress, self.outcome)


URL = "http://localhost:5173"


class UpDownCommandTest(unittest.TestCase):
    def run_main(self, outcome: Outcome, *args: str) -> tuple[int, str, FakeStack]:
        FakeStack.instances.clear()
        FakeStack.outcome = outcome  # type: ignore[attr-defined]
        out = io.StringIO()
        with (
            mock.patch.object(cli, "Stack", FakeStack),
            mock.patch.object(cli, "SubprocessRunner"),
            contextlib.redirect_stdout(out),
        ):
            code = cli.main(list(args))
        return code, out.getvalue(), FakeStack.instances[0]

    def test_up(self) -> None:
        code, out, stack = self.run_main(Outcome(True, URL), "up")
        self.assertEqual(code, 0)
        self.assertEqual(stack.calls, [("up", {"build": False})])
        self.assertEqual(
            out,
            "\n==> Levantar los contenedores\n"
            "    Container sse-ra0-db-1 Started\n"
            "  ✓ Listo.\n"
            "\nSSE levantado: http://localhost:5173\n",
        )

    def test_up_build(self) -> None:
        _, _, stack = self.run_main(Outcome(True, URL), "up", "--build")
        self.assertEqual(stack.calls, [("up", {"build": True})])

    def test_up_que_falla_sale_con_1_y_dice_que_paso(self) -> None:
        error = StackError(
            ErrorKind.PORT_IN_USE,
            "El puerto 5173 está ocupado por otro programa: cambie FRONTEND_PORT "
            "en el archivo .env de la carpeta del SSE.",
        )
        code, out, _ = self.run_main(Outcome(False, URL, error, CONTAINERS), "up")
        self.assertEqual(code, 1)
        self.assertIn("  ✗ El puerto 5173 está ocupado", out)
        self.assertIn("Falló «Levantar los contenedores»: El puerto 5173", out)

    def test_down(self) -> None:
        code, out, stack = self.run_main(Outcome(True, URL), "down")
        self.assertEqual(code, 0)
        self.assertEqual(stack.calls, [("down", {})])
        self.assertIn("se conservan", out)

    def test_ctrl_c(self) -> None:
        out = io.StringIO()
        with (
            mock.patch.object(cli.Stack, "up", side_effect=KeyboardInterrupt),
            mock.patch.object(cli, "SubprocessRunner"),
            contextlib.redirect_stdout(out),
        ):
            code = cli.main(["up"])
        self.assertEqual(code, 130)
        self.assertIn("up` completa lo que falte", out.getvalue())


class FakeReactor:
    """Reemplaza a SimulatedReactor: registra lo que se le pide."""

    instances: list[FakeReactor] = []
    outcome = Outcome(True, URL)

    def __init__(self, profile, runner) -> None:
        self.profile = profile
        self.runner = runner
        self.realtime_url = f"{URL}/realtime"
        self.calls: list[tuple[str, dict]] = []
        FakeReactor.instances.append(self)

    def start(self, progress, *, name: str = "", operator: str = "") -> Outcome:
        self.calls.append(("start", {"name": name, "operator": operator}))
        return self.outcome

    def stop(self, progress) -> Outcome:
        self.calls.append(("stop", {}))
        return self.outcome


class FpgaCommandTest(unittest.TestCase):
    def run_main(self, *args: str, status: ReactorStatus | None = None) -> tuple[int, str]:
        FakeReactor.instances.clear()
        out = io.StringIO()
        with (
            mock.patch.object(cli, "SimulatedReactor", FakeReactor),
            mock.patch.object(cli, "SubprocessRunner"),
            mock.patch.object(cli, "get_reactor_status", return_value=status),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(out),
        ):
            code = cli.main(["fpga", *args])
        return code, out.getvalue()

    def test_start_con_nombre_y_operador(self) -> None:
        code, out = self.run_main("start", "--name", "Práctica", "--operator", "Pérez")
        self.assertEqual(code, 0)
        self.assertEqual(
            FakeReactor.instances[0].calls,
            [("start", {"name": "Práctica", "operator": "Pérez"})],
        )
        self.assertIn(f"{URL}/realtime", out)

    def test_start_sin_nombre_ni_operador(self) -> None:
        self.run_main("start")
        self.assertEqual(
            FakeReactor.instances[0].calls, [("start", {"name": "", "operator": ""})]
        )

    def test_stop(self) -> None:
        code, out = self.run_main("stop")
        self.assertEqual(code, 0)
        self.assertEqual(FakeReactor.instances[0].calls, [("stop", {})])
        self.assertIn("Históricos", out)

    def test_status(self) -> None:
        status = ReactorStatus(ReactorState.ON, name="Práctica", detail="Mensaje retenido: 1")
        code, out = self.run_main("status", status=status)
        self.assertEqual(code, 0)
        self.assertEqual(out, "Reactor simulado (desarrollo): Encendido\n  Ensayo: Práctica\n")
        _, out = self.run_main("status", "--detail", status=status)
        self.assertIn("Mensaje retenido: 1", out)

    def test_status_desconocido_sale_con_1(self) -> None:
        status = ReactorStatus(
            ReactorState.UNKNOWN, detail="is not running", message="Se consulta con el SSE levantado."
        )
        code, out = self.run_main("status", status=status)
        self.assertEqual(code, 1)
        self.assertIn("Desconocido", out)
        self.assertIn("fpga status --detail", out)

    def test_un_perfil_sin_fpga_simulada(self) -> None:
        profile = dataclasses.replace(DEVELOPMENT, simulated_fpga=False)
        with mock.patch.dict(cli.PROFILES, {DEVELOPMENT.key: profile}):
            code, out = self.run_main("start")
        self.assertEqual(code, 1)
        self.assertIn("no tiene reactor simulado", out)
        self.assertEqual(FakeReactor.instances, [])


if __name__ == "__main__":
    unittest.main()
