from __future__ import annotations

import unittest

from sse_launcher.requirements import (
    COMPOSE_V2,
    DOCKER_DAEMON,
    DOCKER_INSTALLED,
    DOCKER_PERMISSION,
    ENV_EXAMPLES,
    Check,
    GroupState,
    check_requirements,
    current_user,
    docker_unavailable,
    start_docker,
)

from .support import (
    DAEMON_DOWN,
    DOCKER_VERSION,
    PERMISSION_DENIED,
    FakeRunner,
    RepoDir,
    docker_runner,
)


class RequirementsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = RepoDir()
        self.addCleanup(self.repo.cleanup)

    def checks(
        self, runner: FakeRunner, group: GroupState = GroupState.ACTIVE
    ) -> dict[str, Check]:
        result = check_requirements(runner, self.repo.path, group_state=lambda: group)
        return {check.key: check for check in result}

    def assert_only_fails(self, checks: dict[str, Check], key: str) -> Check:
        self.assertEqual([k for k, c in checks.items() if c.failed], [key])
        failed = checks[key]
        self.assertTrue(failed.message)
        self.assertTrue(failed.detail)
        return failed

    def test_todo_en_orden(self) -> None:
        checks = self.checks(docker_runner())
        self.assertEqual(
            list(checks),
            [
                DOCKER_INSTALLED,
                COMPOSE_V2,
                DOCKER_DAEMON,
                DOCKER_PERMISSION,
                ENV_EXAMPLES,
            ],
        )
        self.assertTrue(all(c.ok for c in checks.values()))
        self.assertFalse(docker_unavailable(list(checks.values())))

    def test_falta_docker(self) -> None:
        checks = self.checks(FakeRunner())
        failed = self.assert_only_fails(checks, DOCKER_INSTALLED)
        self.assertIn("Docker no está instalado", failed.message)
        # Lo que depende de docker no se puede comprobar.
        for key in (COMPOSE_V2, DOCKER_DAEMON, DOCKER_PERMISSION):
            self.assertIsNone(checks[key].ok)
        self.assertTrue(docker_unavailable(list(checks.values())))

    def test_falta_compose_v2(self) -> None:
        runner = docker_runner(
            compose=(1, "", "docker: unknown command: docker compose\n")
        )
        failed = self.assert_only_fails(self.checks(runner), COMPOSE_V2)
        self.assertIn("Docker Compose v2", failed.message)
        self.assertIn("unknown command", failed.detail)

    def test_compose_v1_no_alcanza(self) -> None:
        failed = self.assert_only_fails(
            self.checks(docker_runner(compose=(0, "1.29.2\n", ""))), COMPOSE_V2
        )
        self.assertIn("docker-compose-plugin", failed.message)

    def test_acepta_la_version_con_v(self) -> None:
        self.assertTrue(
            self.checks(docker_runner(compose=(0, "v2.24.6-desktop.1\n", "")))[
                COMPOSE_V2
            ].ok
        )

    def test_daemon_apagado(self) -> None:
        checks = self.checks(docker_runner(daemon=(1, "", DAEMON_DOWN)))
        failed = self.assert_only_fails(checks, DOCKER_DAEMON)
        self.assertEqual(failed.message, "Docker está apagado o no responde.")
        self.assertIn("failed to connect", failed.detail)
        self.assertIsNone(checks[DOCKER_PERMISSION].ok)
        self.assertTrue(docker_unavailable(list(checks.values())))

    def test_daemon_colgado(self) -> None:
        checks = self.checks(docker_runner(daemon=(124, "", "No terminó en 15 s.")))
        self.assert_only_fails(checks, DOCKER_DAEMON)

    def test_sin_permiso_y_fuera_del_grupo(self) -> None:
        checks = self.checks(
            docker_runner(daemon=(1, "", PERMISSION_DENIED)), GroupState.ABSENT
        )
        failed = self.assert_only_fails(checks, DOCKER_PERMISSION)
        self.assertIn("no tiene permiso", failed.message)
        self.assertIn(
            f"sudo usermod -aG docker {current_user() or '$USER'}", failed.message
        )
        self.assertIsNone(checks[DOCKER_DAEMON].ok)
        self.assertTrue(docker_unavailable(list(checks.values())))

    def test_sin_permiso_falta_volver_a_entrar(self) -> None:
        checks = self.checks(
            docker_runner(daemon=(1, "", PERMISSION_DENIED)), GroupState.PENDING_LOGIN
        )
        failed = self.assert_only_fails(checks, DOCKER_PERMISSION)
        self.assertIn("Ya lo agregaron al grupo docker", failed.message)
        self.assertNotIn("usermod", failed.message)

    def test_sin_permiso_sin_grupo_docker(self) -> None:
        checks = self.checks(
            docker_runner(daemon=(1, "", PERMISSION_DENIED)), GroupState.NO_GROUP
        )
        failed = self.assert_only_fails(checks, DOCKER_PERMISSION)
        self.assertIn("quien administre la máquina", failed.message)

    def test_faltan_env_examples(self) -> None:
        repo = RepoDir(examples=(".env.example",))
        self.addCleanup(repo.cleanup)
        checks = {
            c.key: c
            for c in check_requirements(
                docker_runner(), repo.path, group_state=lambda: GroupState.ACTIVE
            )
        }
        failed = self.assert_only_fails(checks, ENV_EXAMPLES)
        self.assertIn("apps/backend/.env.example", failed.detail)
        self.assertIn("apps/frontend/.env.example", failed.detail)
        self.assertNotIn("  .env.example", failed.detail)
        # No impide consultar Docker.
        self.assertFalse(docker_unavailable(list(checks.values())))

    def test_no_crea_ni_modifica_archivos(self) -> None:
        before = sorted(
            p.relative_to(self.repo.path) for p in self.repo.path.rglob("*")
        )
        self.checks(docker_runner())
        self.assertEqual(
            sorted(p.relative_to(self.repo.path) for p in self.repo.path.rglob("*")),
            before,
        )


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


DESKTOP_CAT = ("systemctl", "--user", "cat", "docker-desktop.service")
DESKTOP_START = ("systemctl", "--user", "start", "docker-desktop")
PKEXEC_START = ("pkexec", "systemctl", "start", "docker")
DOWN = (1, "", DAEMON_DOWN)
UP = (0, "29.1.3\n", "")
NO_UNIT = (1, "", "No files found for docker-desktop.service.\n")
CONTEXT_SHOW = ("docker", "context", "show")


class StartDockerTest(unittest.TestCase):
    def start(self, runner: FakeRunner, group: GroupState = GroupState.ACTIVE):
        self.clock = FakeClock()
        return start_docker(
            runner, sleep=self.clock.sleep, clock=self.clock, group_state=lambda: group
        )

    def engine(self, daemon: list, pkexec: tuple = (0, "", "")) -> FakeRunner:
        return FakeRunner(
            {DOCKER_VERSION: daemon, DESKTOP_CAT: NO_UNIT, PKEXEC_START: pkexec},
            {"docker": "/usr/bin/docker", "pkexec": "/usr/bin/pkexec"},
        )

    def test_ya_estaba_funcionando(self) -> None:
        runner = self.engine([UP])
        result = self.start(runner)
        self.assertTrue(result.ok)
        self.assertEqual(result.message, "Docker ya estaba funcionando.")
        self.assertFalse(runner.called(PKEXEC_START))

    def test_docker_engine_con_pkexec_y_espera(self) -> None:
        runner = self.engine([DOWN, DOWN, DOWN, UP])
        result = self.start(runner)
        self.assertTrue(result.ok, result.message)
        self.assertEqual(result.message, "Docker arrancó.")
        self.assertTrue(runner.called(PKEXEC_START))
        self.assertEqual(self.clock.sleeps, [2.0, 2.0])
        self.assertIn("pkexec systemctl start docker", result.detail)

    def desktop(self, context: tuple) -> FakeRunner:
        return FakeRunner(
            {
                DOCKER_VERSION: [DOWN, UP],
                DESKTOP_CAT: (0, "[Unit]\n", ""),
                DESKTOP_START: (0, "", ""),
                CONTEXT_SHOW: context,
                PKEXEC_START: (0, "", ""),
            },
            {"docker": "/usr/bin/docker", "pkexec": "/usr/bin/pkexec"},
        )

    def test_docker_desktop_sin_contrasena(self) -> None:
        runner = self.desktop((0, "desktop-linux\n", ""))
        result = self.start(runner)
        self.assertTrue(result.ok)
        self.assertTrue(runner.called(DESKTOP_START))
        self.assertFalse(runner.called(PKEXEC_START))

    def test_desktop_y_engine_juntos_manda_el_contexto(self) -> None:
        # Docker Desktop instalado, pero el contexto activo es el de Engine.
        runner = self.desktop((0, "default\n", ""))
        self.assertTrue(self.start(runner).ok)
        self.assertTrue(runner.called(PKEXEC_START))
        self.assertFalse(runner.called(DESKTOP_START))

    def test_desktop_sin_poder_leer_el_contexto(self) -> None:
        runner = self.desktop((1, "", "error\n"))
        self.assertTrue(self.start(runner).ok)
        self.assertTrue(runner.called(DESKTOP_START))

    def test_docker_no_instalado_no_pide_contrasena(self) -> None:
        runner = FakeRunner(
            {DESKTOP_CAT: NO_UNIT, PKEXEC_START: (0, "", "")},
            {"pkexec": "/usr/bin/pkexec"},
        )
        result = self.start(runner)
        self.assertFalse(result.ok)
        self.assertIn("Docker no está instalado", result.message)
        self.assertEqual(runner.calls, [])

    def test_se_cancela_la_contrasena(self) -> None:
        result = self.start(
            self.engine(
                [DOWN],
                pkexec=(
                    126,
                    "",
                    "Error executing command as another user: Request dismissed\n",
                ),
            )
        )
        self.assertFalse(result.ok)
        self.assertEqual(
            result.message,
            "Se canceló el ingreso de la contraseña: Docker sigue apagado.",
        )
        self.assertIn("Request dismissed", result.detail)

    def test_contrasena_incorrecta_o_sin_autorizacion(self) -> None:
        result = self.start(
            self.engine(
                [DOWN],
                pkexec=(
                    127,
                    "",
                    "Error executing command as another user: Not authorized\n",
                ),
            )
        )
        self.assertFalse(result.ok)
        self.assertIn("No se pudo obtener permiso", result.message)

    def test_systemctl_falla(self) -> None:
        result = self.start(
            self.engine(
                [DOWN],
                pkexec=(
                    5,
                    "",
                    "Failed to start docker.service: Unit docker.service not found.\n",
                ),
            )
        )
        self.assertFalse(result.ok)
        self.assertEqual(result.message, "No se pudo arrancar Docker.")
        self.assertIn("Unit docker.service not found", result.detail)

    def test_no_responde_en_60_s(self) -> None:
        result = self.start(self.engine([DOWN]))
        self.assertFalse(result.ok)
        self.assertEqual(result.message, "Docker no respondió en 60 s.")
        self.assertEqual(sum(self.clock.sleeps), 60.0)

    def test_sin_pkexec_ni_docker_desktop(self) -> None:
        runner = FakeRunner(
            {DOCKER_VERSION: DOWN, DESKTOP_CAT: NO_UNIT}, {"docker": "/usr/bin/docker"}
        )
        result = self.start(runner)
        self.assertFalse(result.ok)
        self.assertIn("sudo systemctl start docker", result.message)

    def test_sin_permiso_no_intenta_arrancar(self) -> None:
        runner = self.engine([(1, "", PERMISSION_DENIED)])
        result = self.start(runner, GroupState.ABSENT)
        self.assertFalse(result.ok)
        self.assertIn("usermod", result.message)
        self.assertFalse(runner.called(PKEXEC_START))

    def test_arranca_pero_sin_permiso(self) -> None:
        result = self.start(
            self.engine([DOWN, (1, "", PERMISSION_DENIED)]), GroupState.PENDING_LOGIN
        )
        self.assertFalse(result.ok)
        self.assertTrue(
            result.message.startswith(
                "Docker arrancó, pero su usuario no tiene permiso"
            )
        )


if __name__ == "__main__":
    unittest.main()
