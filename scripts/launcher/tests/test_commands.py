from __future__ import annotations

import os
import sys
import tempfile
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
