from __future__ import annotations

import json
import os
import unittest
from pathlib import Path
from unittest import mock

from sse_launcher.commands import TIMED_OUT, CommandResult
from sse_launcher.profiles import DEVELOPMENT
from sse_launcher.requirements import GroupState
from sse_launcher.stack import (
    BACKEND,
    BUILD_INPUT_FILES,
    CONFIGURATION,
    CONTAINERS,
    DOWN,
    FRONTEND,
    IMAGES,
    MIGRATIONS,
    NODE_MODULES,
    REQUIREMENTS,
    UP_STEPS,
    ErrorKind,
    Event,
    EventKind,
    Outcome,
    Stack,
    build_fingerprint,
    busy_port,
    complete_env_files,
    git_dir,
    port_in_use_error,
    stamp_path,
    translate_up_error,
)

from .support import (
    COMPOSE_VERSION,
    DAEMON_DOWN,
    DOCKER_VERSION,
    FakeRunner,
    RepoDir,
)

ROOT_EXAMPLE = "COMPOSE_PROJECT_NAME=sse-ra0\nFRONTEND_PORT=5173\nBACKEND_PORT=8000\n"

ALEMBIC_UP_TO_DATE = (
    "INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.\n"
    "INFO  [alembic.runtime.migration] Will assume transactional DDL.\n"
)
PORTS = {"db": 5432, "mqtt": 1883, "cas-mock": 8081, "backend": 8000, "frontend": 5173}


def ps_running(
    without_port: tuple[str, ...] = (), unhealthy: tuple[str, ...] = ()
) -> str:
    """`docker compose ps --format json` con todo andando; los servicios de
    `without_port` sin su puerto publicado, como los deja Docker 29 despues
    de un puerto ocupado."""
    rows = []
    for service, port in PORTS.items():
        publishers = (
            []
            if service in without_port
            else [{"URL": "127.0.0.1", "TargetPort": port, "PublishedPort": port, "Protocol": "tcp"}]
        )
        rows.append(
            json.dumps(
                {"Service": service, "State": "running",
                 "Health": "unhealthy" if service in unhealthy else "", "ExitCode": 0,
                 "Status": "Up 1 minute", "Publishers": publishers}
            )
        )
    return "\n".join(rows) + "\n"


ALEMBIC_TWO = ALEMBIC_UP_TO_DATE + (
    "INFO  [alembic.runtime.migration] Running upgrade  -> 0001, base\n"
    "INFO  [alembic.runtime.migration] Running upgrade 0001 -> 0002, sesiones\n"
)


class StackCase(unittest.TestCase):
    """Un repo en un directorio temporal y un Docker falso que responde bien."""

    def setUp(self) -> None:
        self.repo = RepoDir(env_example=ROOT_EXAMPLE, git=True)
        self.addCleanup(self.repo.cleanup)
        self.root = self.repo.path
        # `docker compose` apunta al .env: lo crea el paso de configuracion,
        # que corre antes que cualquier comando de Compose.
        (self.root / ".env").write_text(ROOT_EXAMPLE, encoding="utf-8")
        self.runner = FakeRunner(
            {
                COMPOSE_VERSION: (0, "2.34.0\n", ""),
                DOCKER_VERSION: (0, "29.1.3\n", ""),
                self.compose("build"): (0, "Image sse-ra0-backend Built\n", ""),
                self.compose("up"): (0, "Container sse-ra0-db-1 Started\n", ""),
                self.compose("ps"): (0, ps_running(), ""),
                self.compose("exec", "-T", "frontend"): (0, "frontend@0.1.0\n", ""),
                self.compose("exec", "-T", "backend"): (0, ALEMBIC_UP_TO_DATE, ""),
                self.compose("down"): (0, "Container sse-ra0-db-1 Removed\n", ""),
            },
            {"docker": "/usr/bin/docker", "pkexec": "/usr/bin/pkexec"},
        )
        self.probed: list[str] = []
        self.responding = True
        self.now = 0.0

    def compose(self, *args: str) -> tuple[str, ...]:
        return tuple(DEVELOPMENT.compose_command(*args, root=self.root))

    def probe(self, url: str) -> bool:
        self.probed.append(url)
        return self.responding

    def sleep(self, seconds: float) -> None:
        self.now += seconds

    def stack(self) -> Stack:
        return Stack(
            DEVELOPMENT,
            self.runner,
            root=self.root,
            http_probe=self.probe,
            sleep=self.sleep,
            clock=lambda: self.now,
            group_state=lambda: GroupState.ACTIVE,
        )

    def up(self, *, build: bool = False) -> tuple[Outcome, list[Event]]:
        events: list[Event] = []
        outcome = self.stack().up(events.append, build=build)
        return outcome, events

    def down(self) -> tuple[Outcome, list[Event]]:
        events: list[Event] = []
        outcome = self.stack().down(events.append)
        return outcome, events

    def compose_calls(self) -> list[tuple[str, ...]]:
        """Los comandos de Compose, sin `-p ... --env-file ...`."""
        prefix = len(self.compose())
        return [
            call[prefix:]
            for call in self.runner.calls
            if call[: prefix] == self.compose()
        ]


def started(events: list[Event]) -> list:
    return [e.step for e in events if e.kind is EventKind.STARTED]


def finished(events: list[Event], kind: EventKind) -> list:
    return [e.step for e in events if e.kind is kind]


def output(events: list[Event], step) -> list[str]:
    return [e.text for e in events if e.step == step and e.kind is EventKind.OUTPUT]


class UpOrderTest(StackCase):
    def test_los_pasos_en_orden_y_cada_uno_informa_su_avance(self) -> None:
        outcome, events = self.up()
        self.assertTrue(outcome.ok, outcome.error)
        self.assertEqual(outcome.url, "http://localhost:5173")
        self.assertEqual(started(events), list(UP_STEPS))
        self.assertEqual(finished(events, EventKind.DONE), list(UP_STEPS))
        # Cada paso empieza despues de que termino el anterior.
        marks = [
            (e.step, e.kind) for e in events if e.kind is not EventKind.OUTPUT
        ]
        expected = []
        for step in UP_STEPS:
            expected += [(step, EventKind.STARTED), (step, EventKind.DONE)]
        self.assertEqual(marks, expected)

    def test_los_comandos_en_orden(self) -> None:
        self.up()
        self.assertEqual(
            self.compose_calls(),
            [
                ("build",),
                ("ps", "--format", "json"),
                ("up", "-d"),
                ("ps", "--format", "json"),
                ("exec", "-T", "frontend", "npm", "ls", "--depth=0"),
                ("exec", "-T", "backend", "alembic", "upgrade", "head"),
            ],
        )
        self.assertEqual(
            self.probed, ["http://localhost:8000/health", "http://localhost:5173/"]
        )

    def test_la_salida_de_los_comandos_llega_como_eventos(self) -> None:
        _, events = self.up()
        lines = output(events, CONTAINERS)
        self.assertEqual(lines[0], "$ " + " ".join(self.compose("up", "-d")))
        self.assertIn("Container sse-ra0-db-1 Started", lines)

    def test_puerto_del_backend_del_env(self) -> None:
        (self.root / ".env").write_text("BACKEND_PORT=9000\n", encoding="utf-8")
        self.up()
        self.assertIn("http://localhost:9000/health", self.probed)

    def test_informa_las_migraciones_aplicadas(self) -> None:
        self.runner.responses[self.compose("exec", "-T", "backend")] = (
            0,
            ALEMBIC_TWO,
            "",
        )
        _, events = self.up()
        done = [e.text for e in events if e.step == MIGRATIONS and e.kind is EventKind.DONE]
        self.assertEqual(done, ["Se aplicaron 2 migraciones."])


class IdempotenceTest(StackCase):
    def test_con_el_stack_levantado_no_reconstruye_ni_cambia_los_env(self) -> None:
        self.assertTrue(self.up()[0].ok)
        envs = {
            name: (self.root / name).read_text(encoding="utf-8")
            for name in (".env", "apps/backend/.env", "apps/frontend/.env")
        }
        self.runner.calls.clear()

        outcome, events = self.up()
        self.assertTrue(outcome.ok)
        calls = self.compose_calls()
        self.assertNotIn(("build",), calls)
        self.assertNotIn(("up", "-d", "--no-deps", "-V", "frontend"), calls)
        for name, text in envs.items():
            self.assertEqual((self.root / name).read_text(encoding="utf-8"), text)
        done = {e.step: e.text for e in events if e.kind is EventKind.DONE}
        self.assertEqual(done[IMAGES], "Las imágenes están al día.")
        self.assertEqual(done[MIGRATIONS], "La base ya estaba al día.")

    def test_node_modules_viejo_se_renueva(self) -> None:
        self.runner.responses[self.compose("exec", "-T", "frontend")] = (
            1,
            "",
            "npm error missing: zod@^3.23.8\n",
        )
        outcome, events = self.up()
        self.assertTrue(outcome.ok)
        self.assertIn(("up", "-d", "--no-deps", "-V", "frontend"), self.compose_calls())
        lines = output(events, NODE_MODULES)
        self.assertIn("npm error missing: zod@^3.23.8", lines)
        self.assertIn("Hay que renovar el node_modules del frontend.", lines)

    def test_frontend_caido_renueva_por_las_dudas(self) -> None:
        # El contenedor murio durante el exec: npm ls no llego a revisar nada.
        self.runner.responses[self.compose("exec", "-T", "frontend")] = (137, "", "")
        outcome, events = self.up()
        self.assertTrue(outcome.ok)
        lines = output(events, NODE_MODULES)
        self.assertIn(
            "No se pudieron revisar las dependencias del frontend (puede que no "
            "esté andando): se renuevan por las dudas.",
            lines,
        )
        self.assertNotIn("Hay que renovar el node_modules del frontend.", lines)
        self.assertIn(("up", "-d", "--no-deps", "-V", "frontend"), self.compose_calls())

    def test_node_modules_al_dia_no_muestra_la_salida_de_npm(self) -> None:
        _, events = self.up()
        self.assertNotIn("frontend@0.1.0", output(events, NODE_MODULES))


class UnpublishedPortTest(StackCase):
    """Despues de un puerto ocupado, Docker 29 arranca el contenedor sin
    publicar el puerto: levantar lo recrea."""

    RECREATE = ("up", "-d", "--force-recreate", "--no-deps", "frontend")

    def test_recrea_el_que_quedo_sin_puerto(self) -> None:
        self.runner.responses[self.compose("ps")] = [
            (0, ps_running(), ""),  # antes de up -d
            (0, ps_running(without_port=("frontend",)), ""),
            (0, ps_running(), ""),
        ]
        outcome, events = self.up()
        self.assertTrue(outcome.ok, outcome.error)
        calls = self.compose_calls()
        self.assertEqual(calls.count(self.RECREATE), 1)
        self.assertLess(calls.index(self.RECREATE), calls.index(("exec", "-T", "frontend", "npm", "ls", "--depth=0")))
        done = [e.text for e in events if e.step == CONTAINERS and e.kind is EventKind.DONE]
        self.assertEqual(done, ["Se recrearon los contenedores que habían quedado sin su puerto."])

    def test_con_los_puertos_publicados_no_recrea_nada(self) -> None:
        self.up()
        self.assertFalse(any("--force-recreate" in call for call in self.compose_calls()))

    def test_si_sigue_sin_puerto_falla(self) -> None:
        self.runner.responses[self.compose("ps")] = (
            0,
            ps_running(without_port=("frontend",)),
            "",
        )
        outcome, _ = self.up()
        self.assertFalse(outcome.ok)
        self.assertEqual(outcome.step, CONTAINERS)
        self.assertEqual(outcome.error.kind, ErrorKind.START_FAILED)
        self.assertIn("Interfaz web (frontend)", outcome.error.message)

    def test_compose_sin_publishers_no_recrea(self) -> None:
        # Un Compose que no informa los puertos: no se adivina.
        rows = [
            json.dumps({"Service": s, "State": "running", "Status": "Up"}) for s in PORTS
        ]
        self.runner.responses[self.compose("ps")] = (0, "\n".join(rows), "")
        self.assertTrue(self.up()[0].ok)
        self.assertFalse(any("--force-recreate" in call for call in self.compose_calls()))

    def test_si_ps_falla_sigue(self) -> None:
        self.runner.responses[self.compose("ps")] = (1, "", "boom\n")
        outcome, events = self.up()
        self.assertTrue(outcome.ok)
        lines = output(events, CONTAINERS)
        self.assertIn("No se pudo revisar el estado de los contenedores:", lines)
        self.assertIn("boom", lines)


class UnhealthyTest(StackCase):
    """Compose no espera a una dependencia marcada unhealthy aunque ya se
    haya recuperado: levantar la reinicia antes de `up -d`."""

    def test_reinicia_el_unhealthy_antes_de_up(self) -> None:
        self.runner.responses[self.compose("ps")] = [
            (0, ps_running(unhealthy=("backend",)), ""),
            (0, ps_running(), ""),
        ]
        self.runner.responses[self.compose("restart")] = (0, "", "")
        outcome, events = self.up()
        self.assertTrue(outcome.ok, outcome.error)
        calls = self.compose_calls()
        self.assertLess(calls.index(("restart", "backend")), calls.index(("up", "-d")))
        self.assertIn(
            "No respondían a su chequeo de salud: Servidor (backend). Se reinician.",
            output(events, CONTAINERS),
        )

    def test_sanos_no_reinicia(self) -> None:
        self.up()
        self.assertFalse(any(call[0] == "restart" for call in self.compose_calls()))

    def test_si_falla_el_reinicio(self) -> None:
        self.runner.responses[self.compose("ps")] = (0, ps_running(unhealthy=("db",)), "")
        self.runner.responses[self.compose("restart")] = (1, "", "boom\n")
        outcome, _ = self.up()
        self.assertFalse(outcome.ok)
        self.assertEqual(outcome.step, CONTAINERS)
        self.assertNotIn(("up", "-d"), self.compose_calls())


class BuildTest(StackCase):
    def builds(self, *, build: bool = False) -> bool:
        self.runner.calls.clear()
        self.assertTrue(self.up(build=build)[0].ok)
        return ("build",) in self.compose_calls()

    def test_sin_huella_construye(self) -> None:
        self.assertTrue(self.builds())

    def test_con_la_misma_huella_no_construye(self) -> None:
        self.builds()
        self.assertFalse(self.builds())

    def test_build_fuerza_la_construccion(self) -> None:
        self.builds()
        self.assertTrue(self.builds(build=True))

    def test_si_cambia_una_dependencia_construye(self) -> None:
        self.builds()
        lock = self.root / "apps/frontend/package-lock.json"
        lock.parent.mkdir(parents=True, exist_ok=True)
        lock.write_text("{}", encoding="utf-8")
        self.assertTrue(self.builds())
        self.assertFalse(self.builds())

    def test_si_cambia_el_mock_de_cas_construye(self) -> None:
        self.builds()
        main = self.root / "infra/cas-mock/cas_mock/main.py"
        main.parent.mkdir(parents=True)
        main.write_text("print('hola')\n", encoding="utf-8")
        self.assertTrue(self.builds())

    def test_los_caches_no_cambian_la_huella(self) -> None:
        before = build_fingerprint(self.root)
        for cache in ("__pycache__", ".pytest_cache", ".ruff_cache"):
            path = self.root / "infra/cas-mock" / cache / "x.pyc"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"\0")
        self.assertEqual(build_fingerprint(self.root), before)

    def test_la_huella_se_guarda_en_git(self) -> None:
        self.builds()
        stamp = self.root / ".git" / "sse-dev-up.stamp"
        self.assertEqual(
            stamp.read_text(encoding="utf-8").strip(), build_fingerprint(self.root)
        )

    def test_si_falla_la_construccion_no_guarda_la_huella_ni_sigue(self) -> None:
        self.runner.responses[self.compose("build")] = (
            1,
            "target backend: failed to solve: process did not complete\n",
            "",
        )
        outcome, events = self.up()
        self.assertFalse(outcome.ok)
        self.assertEqual(outcome.error.kind, ErrorKind.BUILD_FAILED)
        self.assertEqual(outcome.step, IMAGES)
        self.assertFalse(stamp_path(self.root).exists())
        self.assertNotIn(CONTAINERS, started(events))

    def test_las_entradas_son_las_de_up_sh(self) -> None:
        self.assertEqual(
            BUILD_INPUT_FILES,
            (
                "infra/docker/backend.Dockerfile",
                "infra/docker/frontend.Dockerfile",
                "apps/backend/pyproject.toml",
                "apps/backend/requirements.lock",
                "apps/frontend/package.json",
                "apps/frontend/package-lock.json",
            ),
        )


class StampPathTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = RepoDir()
        self.addCleanup(self.repo.cleanup)

    def test_worktree(self) -> None:
        real = self.repo.path / "real-git" / "worktrees" / "t"
        real.mkdir(parents=True)
        (self.repo.path / ".git").write_text(f"gitdir: {real}\n", encoding="utf-8")
        self.assertEqual(git_dir(self.repo.path), real)
        self.assertEqual(stamp_path(self.repo.path), real / "sse-dev-up.stamp")

    def test_sin_git_va_al_cache_del_usuario(self) -> None:
        cache = self.repo.path / "cache"
        with mock.patch.dict(os.environ, {"XDG_CACHE_HOME": str(cache)}):
            path = stamp_path(self.repo.path)
        self.assertEqual(path.parent, cache / "sse-launcher")


class EnvFilesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = RepoDir(examples=())
        self.addCleanup(self.repo.cleanup)
        self.root = self.repo.path

    def write(self, name: str, text: str) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def read(self, name: str) -> str:
        return (self.root / name).read_text(encoding="utf-8")

    def test_crea_los_que_faltan(self) -> None:
        self.write(".env.example", "A=1\n")
        self.write("apps/backend/.env.example", "B=2\n")
        changes = complete_env_files(self.root)
        self.assertEqual(self.read(".env"), "A=1\n")
        self.assertEqual(self.read("apps/backend/.env"), "B=2\n")
        self.assertEqual(
            changes,
            [
                ".env creado desde .env.example",
                "apps/backend/.env creado desde apps/backend/.env.example",
            ],
        )

    def test_agrega_las_variables_nuevas_sin_tocar_las_que_estan(self) -> None:
        self.write(
            ".env.example",
            "# comentario\nA=ejemplo\n#  B=comentada\nC=nueva\n\nD=otra # nota\n",
        )
        self.write(".env", "A=mio\nX=propia\n")
        changes = complete_env_files(self.root)
        self.assertEqual(
            self.read(".env"),
            "A=mio\nX=propia\n\n"
            "# Agregadas por el lanzador del SSE desde .env.example\n"
            "C=nueva\nD=otra # nota\n",
        )
        self.assertEqual(
            changes,
            [
                ".env: agregada C (valor de ejemplo)",
                ".env: agregada D (valor de ejemplo)",
            ],
        )

    def test_sin_salto_de_linea_final(self) -> None:
        self.write(".env.example", "A=1\nB=2\n")
        self.write(".env", "A=1")
        complete_env_files(self.root)
        self.assertTrue(self.read(".env").startswith("A=1\n\n# Agregadas"))
        self.assertTrue(self.read(".env").endswith("B=2\n"))

    def test_una_segunda_vez_no_cambia_nada(self) -> None:
        self.write(".env.example", "A=1\nB=2\n")
        self.write(".env", "A=1\n")
        complete_env_files(self.root)
        text = self.read(".env")
        self.assertEqual(complete_env_files(self.root), [])
        self.assertEqual(self.read(".env"), text)

    def test_sin_ejemplo_no_hace_nada(self) -> None:
        self.assertEqual(complete_env_files(self.root), [])
        self.assertFalse((self.root / ".env").exists())


class UpEnvFilesTest(StackCase):
    def test_desde_un_clon_sin_env_los_crea_antes_de_usar_compose(self) -> None:
        (self.root / ".env").unlink()
        (self.root / "apps/backend/.env").write_text("Y=0\n", encoding="utf-8")
        outcome, events = self.up()
        self.assertTrue(outcome.ok, outcome.error)
        self.assertEqual(
            (self.root / ".env").read_text(encoding="utf-8"), ROOT_EXAMPLE
        )
        self.assertIn("X=1", (self.root / "apps/backend/.env").read_text("utf-8"))
        self.assertEqual(
            output(events, CONFIGURATION),
            [
                ".env creado desde .env.example",
                "apps/backend/.env: agregada X (valor de ejemplo)",
                "apps/frontend/.env creado desde apps/frontend/.env.example",
            ],
        )
        # Todos los comandos de Compose usan el .env, no el ejemplo.
        self.assertTrue(self.compose_calls())


class DownTest(StackCase):
    def test_bajar_es_compose_down_sin_borrar_nada(self) -> None:
        outcome, events = self.down()
        self.assertTrue(outcome.ok)
        self.assertEqual(self.compose_calls(), [("down",)])
        self.assertEqual(started(events), [DOWN])
        for call in self.runner.calls:
            for forbidden in ("-v", "--volumes", "--rmi"):
                self.assertNotIn(forbidden, call)

    def test_levantar_tampoco_borra_volumenes_ni_imagenes(self) -> None:
        self.up(build=True)
        for call in self.runner.calls:
            for forbidden in ("-v", "--volumes", "--rmi", "rm", "prune"):
                self.assertNotIn(forbidden, call)

    def test_con_docker_apagado_ya_esta_abajo(self) -> None:
        self.runner.responses[DOCKER_VERSION] = (1, "", DAEMON_DOWN)
        outcome, events = self.down()
        self.assertTrue(outcome.ok)
        self.assertEqual(self.compose_calls(), [])
        self.assertIn(
            Event(DOWN, EventKind.DONE, "El SSE ya estaba abajo."), events
        )

    def test_si_falla(self) -> None:
        self.runner.responses[self.compose("down")] = (1, "", "boom\n")
        outcome, events = self.down()
        self.assertFalse(outcome.ok)
        self.assertEqual(outcome.error.kind, ErrorKind.DOWN_FAILED)
        self.assertIn("boom", output(events, DOWN))


class RequirementsStepTest(StackCase):
    def test_sin_compose_v2_no_ejecuta_nada_mas(self) -> None:
        self.runner.responses[COMPOSE_VERSION] = (1, "", "unknown command\n")
        outcome, events = self.up()
        self.assertFalse(outcome.ok)
        self.assertEqual(outcome.error.kind, ErrorKind.REQUIREMENTS)
        self.assertIn("Docker Compose v2", outcome.error.message)
        self.assertEqual(started(events), [REQUIREMENTS])
        self.assertEqual(self.compose_calls(), [])

    def test_con_docker_apagado_lo_arranca_y_sigue(self) -> None:
        self.runner.responses[DOCKER_VERSION] = [
            (1, "", DAEMON_DOWN),  # requisitos
            (1, "", DAEMON_DOWN),  # start_docker antes de arrancar
            (0, "29.1.3\n", ""),
        ]
        self.runner.responses[("pkexec", "systemctl", "start", "docker")] = (0, "", "")
        outcome, events = self.up()
        self.assertTrue(outcome.ok, outcome.error)
        self.assertTrue(self.runner.called(("pkexec", "systemctl", "start", "docker")))
        done = [e.text for e in events if e.step == REQUIREMENTS and e.kind is EventKind.DONE]
        self.assertEqual(done, ["Docker arrancó."])

    def test_si_no_se_puede_arrancar_docker(self) -> None:
        self.runner.responses[DOCKER_VERSION] = (1, "", DAEMON_DOWN)
        self.runner.responses[("pkexec", "systemctl", "start", "docker")] = (126, "", "")
        outcome, _ = self.up()
        self.assertFalse(outcome.ok)
        self.assertEqual(outcome.error.kind, ErrorKind.REQUIREMENTS)
        self.assertIn("contraseña", outcome.error.message)
        self.assertEqual(self.compose_calls(), [])


class ErrorTranslationTest(StackCase):
    def up_fails(self, output: str, returncode: int = 1):
        self.runner.responses[self.compose("up")] = (returncode, output, "")
        outcome, events = self.up()
        self.assertFalse(outcome.ok)
        self.assertEqual(outcome.step, CONTAINERS)
        self.assertNotIn(NODE_MODULES, started(events))
        failed = [e.text for e in events if e.kind is EventKind.FAILED]
        self.assertEqual(failed, [outcome.error.message])
        return outcome.error

    def test_puerto_ocupado_nombra_la_variable(self) -> None:
        error = self.up_fails(
            "Error response from daemon: driver failed programming external "
            "connectivity on endpoint sse-ra0-frontend-1: Bind for "
            "127.0.0.1:5173 failed: port is already allocated\n"
        )
        self.assertEqual(error.kind, ErrorKind.PORT_IN_USE)
        self.assertIn("El puerto 5173 está ocupado por otro programa", error.message)
        self.assertIn("FRONTEND_PORT", error.message)
        self.assertIn("CAS_SERVICE_URL", error.message)

    def test_puerto_ocupado_segun_el_env(self) -> None:
        (self.root / ".env").write_text("POSTGRES_PORT=6543\n", encoding="utf-8")
        error = port_in_use_error(DEVELOPMENT, 6543, self.root)
        self.assertIn("POSTGRES_PORT", error.message)
        self.assertEqual(
            port_in_use_error(DEVELOPMENT, 5432, self.root).message.count("POSTGRES"),
            0,
        )

    def test_puerto_desconocido(self) -> None:
        error = port_in_use_error(DEVELOPMENT, 9999, self.root)
        self.assertIn("El puerto 9999 está ocupado", error.message)
        self.assertIn(".env", error.message)

    def test_formas_del_error_de_puerto(self) -> None:
        cases = {
            "Bind for 127.0.0.1:5173 failed: port is already allocated": 5173,
            "failed to bind host port for 127.0.0.1:8000:172.18.0.5:8000/tcp: "
            "address already in use": 8000,
            "Error starting userland proxy: listen tcp4 127.0.0.1:5432: bind: "
            "address already in use": 5432,
            "Ports are not available: exposing port TCP 0.0.0.0:1883 -> "
            "0.0.0.0:0: listen tcp 0.0.0.0:1883: bind: address already in use": 1883,
            "listen tcp6 [::]:8081: bind: address already in use": 8081,
            # Docker 29.1, copiado de una prueba real:
            "Error response from daemon: failed to set up container networking: "
            "driver failed programming external connectivity on endpoint "
            "sse-ra0-prueba93-frontend-1 (a495d9fb887c): failed to bind host port "
            "127.0.0.1:15173/tcp: address already in use": 15173,
            "listen tcp :8081: bind: address already in use": 8081,
            "port is already allocated": 0,
            "Container sse-ra0-db-1 Started": None,
        }
        for text, port in cases.items():
            with self.subTest(text=text):
                self.assertEqual(busy_port(text), port)

    def test_fallo_la_construccion(self) -> None:
        error = self.up_fails(
            "target frontend: failed to solve: npm ci exited with 1\n"
        )
        self.assertEqual(error.kind, ErrorKind.BUILD_FAILED)
        self.assertIn("construcción", error.message)

    def test_un_servicio_no_paso_su_chequeo(self) -> None:
        error = self.up_fails(
            "dependency failed to start: container sse-ra0-backend-1 is unhealthy\n"
        )
        self.assertEqual(error.kind, ErrorKind.NOT_RESPONDING)
        self.assertTrue(error.message.startswith("Servidor (backend) no arrancó"))

    def test_compose_no_termino(self) -> None:
        error = translate_up_error(
            DEVELOPMENT,
            CommandResult(("docker",), TIMED_OUT, "", "No terminó en 600 s."),
            self.root,
        )
        self.assertEqual(error.kind, ErrorKind.START_FAILED)
        self.assertIn("tardaron demasiado", error.message)

    def test_otro_error(self) -> None:
        error = self.up_fails("algo inesperado\n")
        self.assertEqual(error.kind, ErrorKind.START_FAILED)

    def test_el_backend_no_responde_a_tiempo(self) -> None:
        self.responding = False
        outcome, events = self.up()
        self.assertFalse(outcome.ok)
        self.assertEqual(outcome.step, BACKEND)
        self.assertEqual(outcome.error.kind, ErrorKind.NOT_RESPONDING)
        self.assertEqual(
            outcome.error.message.split(".")[0],
            "El servidor (backend) no respondió en 120 s",
        )
        self.assertGreaterEqual(self.now, 120)
        self.assertNotIn(MIGRATIONS, started(events))

    def test_el_frontend_no_responde_a_tiempo(self) -> None:
        self.probe = lambda url: url.endswith("/health")  # type: ignore[method-assign]
        outcome, _ = self.up()
        self.assertEqual(outcome.step, FRONTEND)
        self.assertTrue(
            outcome.error.message.startswith(
                "La interfaz web (frontend) no respondió en 120 s"
            )
        )

    def test_fallo_una_migracion(self) -> None:
        self.runner.responses[self.compose("exec", "-T", "backend")] = (
            1,
            "sqlalchemy.exc.ProgrammingError: relation already exists\n",
            "",
        )
        outcome, events = self.up()
        self.assertFalse(outcome.ok)
        self.assertEqual(outcome.step, MIGRATIONS)
        self.assertEqual(outcome.error.kind, ErrorKind.MIGRATION_FAILED)
        self.assertIn("migración", outcome.error.message)
        self.assertIn(
            "sqlalchemy.exc.ProgrammingError: relation already exists",
            output(events, MIGRATIONS),
        )
        self.assertNotIn(FRONTEND, started(events))


if __name__ == "__main__":
    unittest.main()
