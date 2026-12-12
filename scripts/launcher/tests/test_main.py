from __future__ import annotations

import contextlib
import io
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from sse_launcher import __main__ as cli
from sse_launcher.profiles import DEVELOPMENT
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


if __name__ == "__main__":
    unittest.main()
