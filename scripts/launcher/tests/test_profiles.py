from __future__ import annotations

import re
import unittest

from sse_launcher.commands import REPO_ROOT
from sse_launcher.profiles import DEFAULT_PROFILE, DEVELOPMENT, PROFILES, read_env_file

from .support import RepoDir


class DevelopmentProfileTest(unittest.TestCase):
    def test_describe_el_stack_de_desarrollo(self) -> None:
        self.assertIs(DEFAULT_PROFILE, DEVELOPMENT)
        self.assertEqual(list(PROFILES), ["desarrollo"])
        self.assertEqual(DEVELOPMENT.compose_file, "docker-compose.yml")
        self.assertEqual(DEVELOPMENT.project, "sse-ra0")
        self.assertTrue(DEVELOPMENT.simulated_fpga)
        self.assertEqual(
            [s.name for s in DEVELOPMENT.services],
            ["db", "mqtt", "cas-mock", "backend", "frontend"],
        )
        self.assertTrue(all(s.display_name for s in DEVELOPMENT.services))
        self.assertEqual(
            [s.name for s in DEVELOPMENT.services if s.http_check], ["frontend"]
        )
        self.assertEqual(
            [s.name for s in DEVELOPMENT.services if s.healthcheck],
            ["db", "mqtt", "backend"],
        )

    def test_coincide_con_el_compose_y_el_env_example_del_repo(self) -> None:
        # Si se agrega o renombra un servicio en docker-compose.yml, el perfil
        # tiene que acompanarlo.
        compose = (REPO_ROOT / DEVELOPMENT.compose_file).read_text(encoding="utf-8")
        block = compose.split("\nservices:\n", 1)[1].split("\nvolumes:\n", 1)[0]
        parts = re.split(r"^  ([a-z][a-z0-9-]*):$", block, flags=re.MULTILINE)[1:]
        services = dict(zip(parts[::2], parts[1::2]))
        self.assertEqual(sorted(services), sorted(s.name for s in DEVELOPMENT.services))
        # Los que tienen healthcheck en el Compose son los que tienen que
        # estar sanos para "Levantado".
        for service in DEVELOPMENT.services:
            with self.subTest(service=service.name):
                self.assertEqual(
                    "\n    healthcheck:" in services[service.name], service.healthcheck
                )

        example = read_env_file(REPO_ROOT / ".env.example")
        self.assertEqual(example["COMPOSE_PROJECT_NAME"], DEVELOPMENT.project)
        self.assertIn("FRONTEND_PORT", example)


class ComposeCommandTest(unittest.TestCase):
    def check(self, repo: RepoDir, expected_env: list[str]) -> None:
        self.addCleanup(repo.cleanup)
        self.assertEqual(
            DEVELOPMENT.compose_command("ps", "--all", root=repo.path),
            [
                "env",
                "COMPOSE_PROJECT_NAME=sse-ra0",
                "docker",
                "compose",
                "-p",
                "sse-ra0",
                "-f",
                "docker-compose.yml",
                *expected_env,
                "ps",
                "--all",
            ],
        )

    def test_usa_el_env_de_la_raiz(self) -> None:
        self.check(RepoDir(env="FRONTEND_PORT=5173\n"), ["--env-file", ".env"])

    def test_sin_env_usa_el_ejemplo(self) -> None:
        self.check(RepoDir(), ["--env-file", ".env.example"])

    def test_un_env_que_nombra_otro_proyecto_no_cambia_el_stack(self) -> None:
        # En `ps` y `down`, Compose 2.34 usa el COMPOSE_PROJECT_NAME del .env
        # aunque se pase -p: el proyecto tiene que ir tambien en el entorno.
        repo = RepoDir(env="COMPOSE_PROJECT_NAME=otro\n")
        self.check(repo, ["--env-file", ".env"])
        command = DEVELOPMENT.compose_command("down", root=repo.path)
        self.assertEqual(command[:2], ["env", "COMPOSE_PROJECT_NAME=sse-ra0"])

    def test_sin_ninguno_no_pasa_env_file(self) -> None:
        self.check(RepoDir(examples=()), [])


class UrlTest(unittest.TestCase):
    def url(self, repo: RepoDir) -> str:
        self.addCleanup(repo.cleanup)
        return DEVELOPMENT.url(repo.path)

    def test_lee_frontend_port_del_env(self) -> None:
        self.assertEqual(
            self.url(RepoDir(env="FRONTEND_PORT=5180\n")), "http://localhost:5180"
        )

    def test_sin_env_lee_el_ejemplo(self) -> None:
        self.assertEqual(
            self.url(RepoDir(env_example="FRONTEND_PORT=5199\n")),
            "http://localhost:5199",
        )

    def test_sin_valor_usa_el_puerto_por_defecto(self) -> None:
        self.assertEqual(self.url(RepoDir(env="OTRA=1\n")), "http://localhost:5173")
        self.assertEqual(
            self.url(RepoDir(env="FRONTEND_PORT=\n")), "http://localhost:5173"
        )
        self.assertEqual(
            self.url(RepoDir(env="FRONTEND_PORT=abc\n")), "http://localhost:5173"
        )
        self.assertEqual(self.url(RepoDir(examples=())), "http://localhost:5173")


class ReadEnvFileTest(unittest.TestCase):
    def test_env_ilegible_o_no_utf8_no_rompe_la_consulta(self) -> None:
        repo = RepoDir(env="")
        self.addCleanup(repo.cleanup)
        env = repo.path / ".env"
        env.write_bytes(b"X=\xe1\xe9\nFRONTEND_PORT=5180\n")
        self.assertEqual(DEVELOPMENT.url(repo.path), "http://localhost:5180")
        env.unlink()
        env.mkdir()  # .env que no se puede leer como archivo
        self.assertEqual(read_env_file(env), {})

    def test_reglas_de_compose(self) -> None:
        repo = RepoDir(
            examples=(),
            env=(
                "# comentario\n"
                "\n"
                "A=1\n"
                "B = dos \n"
                'C="con # numeral"\n'
                "D='simple'\n"
                "E=valor # comentario al final\n"
                "export F=6\n"
                "linea sin igual\n"
                "G=a=b\n"
            ),
        )
        self.addCleanup(repo.cleanup)
        self.assertEqual(
            read_env_file(repo.path / ".env"),
            {
                "A": "1",
                "B": "dos",
                "C": "con # numeral",
                "D": "simple",
                "E": "valor",
                "F": "6",
                "G": "a=b",
            },
        )


if __name__ == "__main__":
    unittest.main()
