from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

from sse_launcher.commands import (
    NOT_FOUND,
    REPO_ROOT,
    TIMED_OUT,
    CommandResult,
    SubprocessRunner,
)


class SubprocessRunnerTest(unittest.TestCase):
    def test_la_raiz_del_repo_es_la_del_compose(self) -> None:
        self.assertTrue((REPO_ROOT / "docker-compose.yml").is_file())

    def test_ejecuta_desde_la_raiz_aunque_se_abra_desde_otro_lado(self) -> None:
        previous = Path.cwd()
        with tempfile.TemporaryDirectory() as other:
            os.chdir(other)
            try:
                result = SubprocessRunner().run(
                    [sys.executable, "-c", "import os; print(os.getcwd())"]
                )
            finally:
                os.chdir(previous)
        self.assertTrue(result.ok)
        self.assertEqual(Path(result.stdout.strip()), REPO_ROOT)

    def test_los_argumentos_no_pasan_por_un_shell(self) -> None:
        literal = "$HOME; echo inyectado `id` && *"
        result = SubprocessRunner().run(
            [sys.executable, "-c", "import sys; print(sys.argv[1])", literal]
        )
        self.assertEqual(result.stdout.strip(), literal)

    def test_captura_codigo_y_salidas(self) -> None:
        code = (
            "import sys; print('afuera'); print('error', file=sys.stderr); sys.exit(3)"
        )
        result = SubprocessRunner().run([sys.executable, "-c", code])
        self.assertEqual(
            (result.returncode, result.stdout, result.stderr),
            (3, "afuera\n", "error\n"),
        )
        self.assertFalse(result.ok)

    def test_programa_inexistente(self) -> None:
        result = SubprocessRunner().run(["no-existe-este-programa-sse"])
        self.assertEqual(result.returncode, NOT_FOUND)
        self.assertTrue(result.stderr)

    def test_tiempo_agotado(self) -> None:
        result = SubprocessRunner().run(
            [sys.executable, "-c", "import time; time.sleep(5)"], timeout=0.2
        )
        self.assertEqual(result.returncode, TIMED_OUT)
        self.assertIn("No terminó en 0.2 s.", result.stderr)

    def test_which(self) -> None:
        runner = SubprocessRunner()
        self.assertIsNotNone(runner.which(Path(sys.executable).name))
        self.assertIsNone(runner.which("no-existe-este-programa-sse"))


class StreamTest(unittest.TestCase):
    def stream(self, code: str, **kwargs) -> tuple[CommandResult, list[str]]:
        lines: list[str] = []
        result = SubprocessRunner().stream(
            [sys.executable, "-c", code], lines.append, **kwargs
        )
        return result, lines

    def test_entrega_cada_linea_con_la_salida_de_error_mezclada(self) -> None:
        code = (
            "import sys\n"
            "print('uno', flush=True)\n"
            "print('dos', file=sys.stderr, flush=True)\n"
            "print('tres', flush=True)\n"
            "sys.exit(2)\n"
        )
        result, lines = self.stream(code)
        self.assertEqual(lines, ["uno", "dos", "tres"])
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "uno\ndos\ntres\n")
        self.assertEqual(result.stderr, "")

    def test_las_lineas_llegan_antes_de_que_termine(self) -> None:
        arrivals: list[float] = []
        start = time.monotonic()
        code = "import time; print('ya', flush=True); time.sleep(0.6); print('fin')"
        SubprocessRunner().stream(
            [sys.executable, "-c", code],
            lambda line: arrivals.append(time.monotonic() - start),
        )
        self.assertEqual(len(arrivals), 2)
        self.assertLess(arrivals[0], arrivals[1] - 0.4)

    def test_desde_la_raiz_y_sin_entrada(self) -> None:
        code = "import os, sys; print(os.getcwd()); print(repr(sys.stdin.read()))"
        result, lines = self.stream(code)
        self.assertEqual(lines, [str(REPO_ROOT), "''"])
        self.assertTrue(result.ok)

    def test_programa_inexistente(self) -> None:
        lines: list[str] = []
        result = SubprocessRunner().stream(["no-existe-este-programa-sse"], lines.append)
        self.assertEqual(result.returncode, NOT_FOUND)
        self.assertEqual(lines, [])

    def test_tiempo_agotado_corta_tambien_a_los_hijos(self) -> None:
        # Como `docker compose`, que corre como hijo de `docker`: el hijo
        # hereda la salida y la mantiene abierta.
        code = (
            "import subprocess, sys, time\n"
            "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
            "print('arranco', flush=True)\n"
            "time.sleep(30)\n"
        )
        start = time.monotonic()
        result, lines = self.stream(code, timeout=0.5)
        self.assertLess(time.monotonic() - start, 10)
        self.assertEqual(result.returncode, TIMED_OUT)
        self.assertEqual(lines, ["arranco"])
        self.assertIn("No terminó en 0.5 s.", result.stderr)


class CommandResultTest(unittest.TestCase):
    def test_detalle(self) -> None:
        result = CommandResult(
            ("docker", "compose", "ps", "--format", "{{.Name}}"), 1, "", "boom\n"
        )
        self.assertEqual(
            result.detail(),
            "$ docker compose ps --format '{{.Name}}'\n(código de salida 1)\nboom",
        )


if __name__ == "__main__":
    unittest.main()
