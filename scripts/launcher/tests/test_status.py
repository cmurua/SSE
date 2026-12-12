from __future__ import annotations

import http.server
import json
import os
import socket
import threading
import unittest
from unittest import mock

from sse_launcher.profiles import DEVELOPMENT
from sse_launcher.status import (
    Container,
    ServiceState,
    StackState,
    StackStatus,
    get_status,
    http_responds,
    overall_state,
    parse_ps,
    service_state,
)

from .support import (
    COMPOSE_PS,
    DAEMON_DOWN,
    PERMISSION_DENIED,
    FakeRunner,
    RepoDir,
    docker_runner,
    fixture,
)


class StatusTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = RepoDir(env="FRONTEND_PORT=5173\n")
        self.addCleanup(self.repo.cleanup)
        self.probed: list[str] = []

    def status(
        self, runner: FakeRunner, *, frontend_responds: bool = True
    ) -> StackStatus:
        def probe(url: str) -> bool:
            self.probed.append(url)
            return frontend_responds

        return get_status(DEVELOPMENT, runner, root=self.repo.path, http_probe=probe)

    def services(self, status: StackStatus) -> dict[str, ServiceState]:
        return {s.service.name: s.state for s in status.services}

    # --- Un test por estado, con salidas grabadas de docker compose ps -------

    def test_abajo_con_los_contenedores_detenidos(self) -> None:
        # Salida real despues de `docker compose stop`: el frontend (npm)
        # termina con 143 por el SIGTERM, y no es un error.
        status = self.status(docker_runner(fixture("ps_abajo.jsonl")))
        self.assertEqual(status.state, StackState.DOWN)
        self.assertEqual(set(self.services(status).values()), {ServiceState.STOPPED})
        self.assertEqual(self.probed, [])

    def test_abajo_sin_contenedores(self) -> None:
        # Despues de `docker compose down`, o en un clon que nunca se levanto.
        status = self.status(docker_runner(""))
        self.assertEqual(status.state, StackState.DOWN)
        self.assertEqual(set(self.services(status).values()), {ServiceState.STOPPED})

    def test_iniciando_con_healthchecks_en_starting(self) -> None:
        status = self.status(docker_runner(fixture("ps_iniciando.jsonl")))
        self.assertEqual(status.state, StackState.STARTING)
        services = self.services(status)
        self.assertEqual(services["db"], ServiceState.STARTING)
        self.assertEqual(services["mqtt"], ServiceState.STARTING)
        self.assertEqual(services["cas-mock"], ServiceState.RUNNING)
        self.assertEqual(services["backend"], ServiceState.STOPPED)

    def test_iniciando_antes_de_que_el_contenedor_figure_corriendo(self) -> None:
        # Grabado: Docker pone el healthcheck en "starting" un instante antes
        # de pasar el State a "running".
        status = self.status(docker_runner(fixture("ps_arrancando_contenedor.jsonl")))
        self.assertEqual(status.state, StackState.STARTING)
        self.assertEqual(self.services(status)["db"], ServiceState.STARTING)

    def test_iniciando_mientras_el_frontend_no_responde(self) -> None:
        status = self.status(
            docker_runner(fixture("ps_frontend_recien_arrancado.jsonl")),
            frontend_responds=False,
        )
        self.assertEqual(status.state, StackState.STARTING)
        self.assertEqual(self.services(status)["frontend"], ServiceState.STARTING)
        self.assertEqual(self.probed, ["http://localhost:5173"])

    def test_levantado(self) -> None:
        status = self.status(docker_runner(fixture("ps_levantado.jsonl")))
        self.assertEqual(status.state, StackState.UP)
        self.assertEqual(set(self.services(status).values()), {ServiceState.RUNNING})
        self.assertEqual(status.url, "http://localhost:5173")
        self.assertEqual(self.probed, ["http://localhost:5173"])

    def test_levantado_con_el_formato_de_compose_anterior_a_2_21(self) -> None:
        status = self.status(docker_runner(fixture("ps_levantado_array.json")))
        self.assertEqual(status.state, StackState.UP)

    def test_parcial_con_el_frontend_detenido(self) -> None:
        # Grabado despues de `docker compose stop frontend`.
        status = self.status(docker_runner(fixture("ps_parcial.jsonl")))
        self.assertEqual(status.state, StackState.PARTIAL)
        services = self.services(status)
        self.assertEqual(services.pop("frontend"), ServiceState.STOPPED)
        self.assertEqual(set(services.values()), {ServiceState.RUNNING})
        # Sin el contenedor corriendo no se consulta el puerto.
        self.assertEqual(self.probed, [])

    def test_con_errores_por_un_healthcheck_que_falla(self) -> None:
        status = self.status(docker_runner(fixture("ps_backend_unhealthy.jsonl")))
        self.assertEqual(status.state, StackState.ERROR)
        backend = next(s for s in status.services if s.service.name == "backend")
        self.assertEqual(backend.state, ServiceState.ERROR)
        self.assertIn("chequeo de salud", backend.detail)

    def test_con_errores_por_un_servicio_que_termino_mal(self) -> None:
        status = self.status(
            docker_runner(fixture("ps_backend_termino_con_error.jsonl"))
        )
        self.assertEqual(status.state, StackState.ERROR)
        backend = next(s for s in status.services if s.service.name == "backend")
        self.assertIn("código 1", backend.detail)

    def test_docker_no_disponible(self) -> None:
        runner = docker_runner(daemon=(1, "", DAEMON_DOWN))
        status = self.status(runner)
        self.assertEqual(status.state, StackState.DOCKER_UNAVAILABLE)
        self.assertEqual(set(self.services(status).values()), {ServiceState.UNKNOWN})
        self.assertEqual(
            [c.message for c in status.failed_checks],
            ["Docker está apagado o no responde."],
        )
        self.assertFalse(runner.called(COMPOSE_PS))

    def test_docker_no_disponible_sin_permiso(self) -> None:
        status = self.status(docker_runner(daemon=(1, "", PERMISSION_DENIED)))
        self.assertEqual(status.state, StackState.DOCKER_UNAVAILABLE)

    def test_docker_no_instalado(self) -> None:
        status = self.status(FakeRunner())
        self.assertEqual(status.state, StackState.DOCKER_UNAVAILABLE)

    # --- Casos que no son de un estado en particular --------------------------

    def test_ps_falla(self) -> None:
        runner = docker_runner(
            ps=(
                1,
                "",
                "error while interpolating services.db.environment.POSTGRES_USER\n",
            )
        )
        status = self.status(runner)
        self.assertEqual(status.state, StackState.UNKNOWN)
        self.assertIn("error while interpolating", status.detail)

    def test_ps_devuelve_algo_que_no_es_json(self) -> None:
        status = self.status(docker_runner("esto no es json\n"))
        self.assertEqual(status.state, StackState.UNKNOWN)

    def test_consulta_el_proyecto_fijado_por_el_perfil(self) -> None:
        runner = docker_runner("")
        self.status(runner)
        ps = next(call for call in runner.calls if call[: len(COMPOSE_PS)] == COMPOSE_PS)
        self.assertEqual(
            ps,
            (
                "env",
                "COMPOSE_PROJECT_NAME=sse-ra0",
                "docker",
                "compose",
                "-p",
                "sse-ra0",
                "-f",
                "docker-compose.yml",
                "--env-file",
                ".env",
                "ps",
                "--all",
                "--format",
                "json",
            ),
        )

    def test_un_env_example_faltante_no_impide_consultar(self) -> None:
        repo = RepoDir(examples=(".env.example",))
        self.addCleanup(repo.cleanup)
        status = get_status(
            DEVELOPMENT,
            docker_runner(fixture("ps_levantado.jsonl")),
            root=repo.path,
            http_probe=lambda url: True,
        )
        self.assertEqual(status.state, StackState.UP)
        self.assertEqual(len(status.failed_checks), 1)

    def test_ignora_servicios_que_no_son_del_perfil(self) -> None:
        rows = [json.loads(line) for line in fixture("ps_levantado.jsonl").splitlines()]
        rows.append(
            {
                "Service": "otro",
                "State": "exited",
                "Health": "",
                "ExitCode": 1,
                "Status": "Exited (1)",
            }
        )
        status = self.status(docker_runner("\n".join(json.dumps(r) for r in rows)))
        self.assertEqual(status.state, StackState.UP)


class ServiceStateTest(unittest.TestCase):
    """Casos de Docker que no aparecen en las salidas grabadas."""

    def state(
        self, name: str, *, http: bool = True, **container: object
    ) -> ServiceState:
        fields = {"service": name, "state": "running", "health": "", "exit_code": 0}
        fields.update(container)
        service = DEVELOPMENT.service(name)
        return service_state(service, Container(**fields), lambda: http).state

    def test_con_healthcheck_tiene_que_estar_sano(self) -> None:
        self.assertEqual(self.state("db", health="healthy"), ServiceState.RUNNING)
        # Corriendo sin informar salud: no alcanza para "Levantado".
        self.assertEqual(self.state("db", health=""), ServiceState.STARTING)
        # Sin healthcheck en el Compose, alcanza con que corra.
        self.assertEqual(self.state("cas-mock", health=""), ServiceState.RUNNING)

    def test_reiniciandose(self) -> None:
        self.assertEqual(
            self.state("backend", state="restarting", exit_code=1), ServiceState.ERROR
        )
        self.assertEqual(
            self.state("backend", state="restarting", exit_code=0),
            ServiceState.STARTING,
        )

    def test_terminados(self) -> None:
        for code, expected in [
            (0, ServiceState.STOPPED),
            (137, ServiceState.STOPPED),
            (143, ServiceState.STOPPED),
            (1, ServiceState.ERROR),
            (2, ServiceState.ERROR),
            (255, ServiceState.ERROR),
        ]:
            with self.subTest(code=code):
                self.assertEqual(
                    self.state("backend", state="exited", exit_code=code), expected
                )
        self.assertEqual(self.state("backend", state="dead"), ServiceState.ERROR)

    def test_creados_o_pausados_cuentan_como_detenidos(self) -> None:
        for docker_state in ("created", "paused", "removing"):
            with self.subTest(state=docker_state):
                self.assertEqual(
                    self.state("backend", state=docker_state), ServiceState.STOPPED
                )

    def test_estado_desconocido(self) -> None:
        self.assertEqual(self.state("backend", state="otro"), ServiceState.UNKNOWN)
        self.assertEqual(
            overall_state([ServiceState.RUNNING, ServiceState.UNKNOWN]),
            StackState.UNKNOWN,
        )

    def test_frontend_sin_http(self) -> None:
        self.assertEqual(self.state("frontend", http=False), ServiceState.STARTING)
        self.assertEqual(self.state("frontend", http=True), ServiceState.RUNNING)

    def test_varios_contenedores_por_servicio_usa_el_que_corre(self) -> None:
        rows = [json.loads(line) for line in fixture("ps_levantado.jsonl").splitlines()]
        rows.insert(0, {"Service": "backend", "State": "exited", "ExitCode": 1})
        status = get_status(
            DEVELOPMENT,
            docker_runner("\n".join(json.dumps(r) for r in rows)),
            http_probe=lambda url: True,
        )
        self.assertEqual(status.state, StackState.UP)


class ParsePsTest(unittest.TestCase):
    def test_ambos_formatos_dan_lo_mismo(self) -> None:
        self.assertEqual(
            parse_ps(fixture("ps_levantado.jsonl")),
            parse_ps(fixture("ps_levantado_array.json")),
        )

    def test_campos(self) -> None:
        containers = {c.service: c for c in parse_ps(fixture("ps_parcial.jsonl"))}
        self.assertEqual(
            containers["frontend"],
            Container("frontend", "exited", "", 143, "Exited (143) 1 second ago"),
        )
        self.assertEqual(containers["db"].health, "healthy")

    def test_vacio(self) -> None:
        self.assertEqual(parse_ps(""), [])
        self.assertEqual(parse_ps("[]"), [])

    def test_puertos_publicados(self) -> None:
        rows = [
            {
                "Service": "frontend",
                "State": "running",
                "Publishers": [
                    {"URL": "127.0.0.1", "TargetPort": 5173, "PublishedPort": 5173},
                    {"URL": "::1", "TargetPort": 5173, "PublishedPort": 5173},
                    # Expuesto pero no publicado.
                    {"URL": "", "TargetPort": 9229, "PublishedPort": 0},
                ],
            },
            {"Service": "backend", "State": "running", "Publishers": []},
            {"Service": "db", "State": "running"},
        ]
        containers = {
            c.service: c for c in parse_ps("\n".join(json.dumps(r) for r in rows))
        }
        self.assertEqual(containers["frontend"].published_ports, (5173,))
        self.assertEqual(containers["backend"].published_ports, ())
        self.assertIsNone(containers["db"].published_ports)

    def test_publishers_invalido(self) -> None:
        with self.assertRaises(TypeError):
            parse_ps(json.dumps({"Service": "db", "Publishers": "5432"}))


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(int(self.path.strip("/") or 200))
        self.end_headers()

    def log_message(self, *args: object) -> None:
        pass


class HttpRespondsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def test_responde(self) -> None:
        self.assertTrue(http_responds(f"{self.base}/200"))
        self.assertTrue(http_responds(f"{self.base}/404"))

    def test_error_del_servidor(self) -> None:
        self.assertFalse(http_responds(f"{self.base}/502"))

    def test_no_usa_el_proxy_del_entorno(self) -> None:
        # En una red con proxy, la request a localhost tiene que ir directo.
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            closed = sock.getsockname()[1]
        proxy = f"http://127.0.0.1:{closed}"
        env = {"http_proxy": proxy, "HTTP_PROXY": proxy, "no_proxy": "", "NO_PROXY": ""}
        with mock.patch.dict(os.environ, env):
            self.assertTrue(http_responds(f"{self.base}/200"))

    def test_nadie_escucha(self) -> None:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        self.assertFalse(http_responds(f"http://127.0.0.1:{port}", timeout=1))


if __name__ == "__main__":
    unittest.main()
