"""Reactor simulado: lectura de la señal retenida, comandos y operaciones."""

from __future__ import annotations

import dataclasses
import json
import unittest

from sse_launcher.commands import REPO_ROOT, CommandResult
from sse_launcher.fpga import (
    CLOSED_MARK,
    DATABASE_HEADER,
    MAX_SHOWN,
    DEFAULT_TOPIC,
    NO_MESSAGE,
    OPEN_MARK,
    PUBLISH_OFF,
    PUBLISH_ON,
    STACK_DOWN_MESSAGE,
    WAIT_CLOSED,
    WAIT_OPEN,
    InvalidPayload,
    ReactorState,
    SimulatedReactor,
    database_state,
    fpga_command,
    get_reactor_status,
    parse_sermo,
    read_command,
    sermo_topic,
    start_args,
    status_from_result,
    stop_and_down,
)
from sse_launcher.profiles import DEVELOPMENT, read_env_file
from sse_launcher.stack import DOWN, ErrorKind, Event, EventKind, Outcome

from .support import FakeRunner, RepoDir

URL = "http://localhost:5173"
# Lo que imprime `fpga.py status` sobre la base.
DB_CLOSED = (
    "--- Estado en la base (lo que hizo el backend) ---\n"
    "Operaciones en la base: 2\n"
    f"{CLOSED_MARK}\n"
)
DB_OPEN = (
    "--- Estado en la base (lo que hizo el backend) ---\n"
    "Operaciones en la base: 3\n"
    f"{OPEN_MARK} 3f1c - Práctica Reactores I\n"
    "  operador: Dra. Pérez\n"
)


def result(returncode: int, stdout: str = "", stderr: str = "") -> CommandResult:
    return CommandResult(("docker",), returncode, stdout, stderr)


class TopicTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = RepoDir()
        self.addCleanup(self.repo.cleanup)
        self.backend = self.repo.path / "apps" / "backend"

    def test_sale_del_env_del_backend(self) -> None:
        (self.backend / ".env").write_text("MQTT_TOPIC_SERMO=lab/sermo\n", encoding="utf-8")
        self.assertEqual(sermo_topic(self.repo.path), "lab/sermo")

    def test_sin_env_usa_el_ejemplo(self) -> None:
        (self.backend / ".env.example").write_text(
            "MQTT_TOPIC_SERMO=ejemplo/sermo\n", encoding="utf-8"
        )
        self.assertEqual(sermo_topic(self.repo.path), "ejemplo/sermo")

    def test_sin_la_variable_usa_el_default_del_backend(self) -> None:
        (self.backend / ".env").write_text("MQTT_TOPIC_SERMO=\n", encoding="utf-8")
        self.assertEqual(sermo_topic(self.repo.path), DEFAULT_TOPIC)
        self.assertEqual(DEFAULT_TOPIC, "ra0/sermo")

    def test_sin_archivos_usa_el_default(self) -> None:
        self.assertEqual(sermo_topic(self.repo.path / "no-existe"), DEFAULT_TOPIC)

    def test_el_default_es_el_del_ejemplo_del_repo(self) -> None:
        example = read_env_file(REPO_ROOT / "apps/backend/.env.example")
        self.assertEqual(example["MQTT_TOPIC_SERMO"], DEFAULT_TOPIC)


class ParseTest(unittest.TestCase):
    """Las dos formas que publica fpga.py, y las que acepta el backend."""

    def test_json_encendido_con_nombre_y_operador(self) -> None:
        status = parse_sermo(
            '{"sermo": true, "timestamp": "2026-12-12T15:00:00+00:00", '
            '"source": "fpga-simulada", '
            '"operation": {"name": "Práctica\\n Reactores", "operator": "Dra. Pérez"}}'
        )
        self.assertIs(status.state, ReactorState.ON)
        self.assertEqual(status.name, "Práctica Reactores")
        self.assertEqual(status.operator, "Dra. Pérez")
        self.assertIn("fpga-simulada", status.detail)

    def test_json_encendido_sin_datos_del_ensayo(self) -> None:
        status = parse_sermo('{"sermo": true, "operation": "no es un objeto"}')
        self.assertIs(status.state, ReactorState.ON)
        self.assertEqual((status.name, status.operator), ("", ""))

    def test_json_apagado(self) -> None:
        status = parse_sermo('{"sermo": false, "source": "fpga-simulada"}')
        self.assertIs(status.state, ReactorState.OFF)

    def test_forma_corta(self) -> None:
        self.assertIs(parse_sermo("1\n").state, ReactorState.ON)
        self.assertIs(parse_sermo("0\n").state, ReactorState.OFF)
        # Los demas valores que acepta el backend (app/mqtt/schemas.py).
        for payload in ("true", "ON", "yes", "operando"):
            self.assertIs(parse_sermo(payload).state, ReactorState.ON, payload)
        for payload in ("false", "OFF", "no", "detenido"):
            self.assertIs(parse_sermo(payload).state, ReactorState.OFF, payload)

    def test_sermo_del_json_como_lo_acepta_el_backend(self) -> None:
        self.assertIs(parse_sermo('{"sermo": 1}').state, ReactorState.ON)
        self.assertIs(parse_sermo('{"sermo": "false"}').state, ReactorState.OFF)

    def test_vacio_es_sin_senal(self) -> None:
        # Es como el broker borra un retenido: no se sabe, no es "apagado".
        self.assertIs(parse_sermo("  \n").state, ReactorState.NO_SIGNAL)

    def test_casos_borde_como_el_backend(self) -> None:
        # Probados contra parse_sermo_payload del backend: lo que el backend
        # descarta es Desconocido, y lo que toma tiene el mismo valor.
        same = {
            '{"sermo": 1.0}': ReactorState.ON,
            '{"sermo": 0.0}': ReactorState.OFF,
            '{"sermo": "T"}': ReactorState.ON,
            '{"sermo": "YES"}': ReactorState.ON,
            '{"sermo": true, "timestamp": 1700000000}': ReactorState.ON,
            '{"sermo": true, "timestamp": "1700000000.5"}': ReactorState.ON,
            '{"sermo": true, "timestamp": "2026-12-12"}': ReactorState.ON,
            '{"sermo": true, "timestamp": "2026-12-12 15:00:00"}': ReactorState.ON,
            '{"sermo": true, "timestamp": "2026-12-12T15:00:00Z"}': ReactorState.ON,
            '{"sermo": true, "timestamp": "2026-12-12T15:00:00.12+00:00"}': ReactorState.ON,
            '{"sermo": true, "timestamp": "2026-12-12T15:00:00.1234567"}': ReactorState.ON,
            '{"sermo": true, "timestamp": "2026-12-12T15:00:00,5"}': ReactorState.ON,
            '{"sermo": true, "timestamp": null, "source": ""}': ReactorState.ON,
            " ON ": ReactorState.ON,
        }
        for payload, state in same.items():
            with self.subTest(payload=payload):
                self.assertIs(parse_sermo(payload).state, state)
        for payload in (
            '{"sermo": " yes "}',
            '{"sermo": 1.5}',
            '{"sermo": true, "timestamp": "nope"}',
            '{"sermo": true, "timestamp": ""}',
            '{"sermo": true, "timestamp": "2026-13-45T00:00:00"}',
            '{"sermo": true, "timestamp": true}',
            '{"sermo": true, "timestamp": []}',
            '{"sermo": true, "source": 5}',
        ):
            with self.subTest(payload=payload), self.assertRaises(InvalidPayload):
                parse_sermo(payload)

    def test_timestamp_como_el_backend(self) -> None:
        # Resultado de parse_sermo_payload del backend para cada timestamp.
        cases = {
            "2026-09-30T15:58:07.793663+00:00": True,
            "2026-09-30T15:58:07+0300": True,
            "2026-09-30t15:58:07": True,
            "2026-09-30T15:58:07z": True,
            "2026-09-30T15:58": True,
            "2026-09-30T15:58:07.1234567": True,
            "2026-09-30T15:58:07,5": True,
            "-62135596801": True,
            253402300800: True,
            2.1e10: True,
            "2026-09-30T15:58:07+03": False,
            "2026-09-30T15:58:07 +03:00": False,
            "2026-09-30T15:58:07+03:00:00": False,
            "2026-09-30T15": False,
            "20260930T155807": False,
            "2026-9-30": False,
            "30/09/2026": False,
            "1e15": False,
            "99999999999999999999": False,
            1e15: False,
            -1e16: False,
        }
        for timestamp, valid in cases.items():
            payload = json.dumps({"sermo": True, "timestamp": timestamp})
            with self.subTest(timestamp=timestamp):
                if valid:
                    self.assertIs(parse_sermo(payload).state, ReactorState.ON)
                else:
                    with self.assertRaises(InvalidPayload):
                        parse_sermo(payload)

    def test_metadatos_que_no_son_texto_se_ignoran_como_en_el_backend(self) -> None:
        status = parse_sermo('{"sermo": true, "operation": {"name": 5, "operator": ["x"]}}')
        self.assertIs(status.state, ReactorState.ON)
        self.assertEqual((status.name, status.operator), ("", ""))

    def test_caracteres_de_control_no_llegan_a_la_pantalla(self) -> None:
        status = parse_sermo(
            '{"sermo": true, "operation": {"name": "A\\u001b]0;hack\\u0007B", '
            '"operator": "\\u009bC"}}'
        )
        for text in (status.name, status.operator, status.detail):
            self.assertNotRegex(text, r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
        self.assertTrue(status.name.startswith("A"))

    def test_un_nombre_largo_se_recorta(self) -> None:
        status = parse_sermo('{"sermo": true, "operation": {"name": "%s"}}' % ("x" * 500))
        self.assertEqual(len(status.name), MAX_SHOWN)
        self.assertTrue(status.name.endswith("…"))

    def test_mensaje_invalido(self) -> None:
        for payload in (
            "encendido?",
            "[true]",
            '{"estado": true}',
            '{"sermo": "quizas"}',
            '{"sermo": 2}',
            '{"sermo": null}',
        ):
            with self.subTest(payload=payload), self.assertRaises(InvalidPayload):
                parse_sermo(payload)


class StatusTest(unittest.TestCase):
    def test_con_mensaje_retenido(self) -> None:
        status = status_from_result(result(0, '{"sermo": true}\n'))
        self.assertIs(status.state, ReactorState.ON)

    def test_sin_mensaje_retenido(self) -> None:
        status = status_from_result(result(NO_MESSAGE, "Timed out\n"))
        self.assertIs(status.state, ReactorState.NO_SIGNAL)
        self.assertEqual(status.message, "")

    def test_mensaje_invalido_es_desconocido_y_encender_lo_reemplaza(self) -> None:
        status = status_from_result(result(0, "basura\n"))
        self.assertIs(status.state, ReactorState.UNKNOWN)
        self.assertIn("«Encender reactor»", status.message)
        self.assertIn("basura", status.detail)

    def test_broker_detenido_es_desconocido(self) -> None:
        status = status_from_result(result(1, "", 'service "mqtt" is not running\n'))
        self.assertIs(status.state, ReactorState.UNKNOWN)
        self.assertEqual(status.message, STACK_DOWN_MESSAGE)
        self.assertIn("is not running", status.detail)

    def test_otro_error_es_desconocido(self) -> None:
        status = status_from_result(result(1, "", "Error response from daemon\n"))
        self.assertIs(status.state, ReactorState.UNKNOWN)
        self.assertIn("detalle", status.message)


class CommandTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = RepoDir(env="FRONTEND_PORT=5173\n")
        self.addCleanup(self.repo.cleanup)
        (self.repo.path / "apps/backend/.env").write_text(
            "MQTT_TOPIC_SERMO=ra0/sermo\n", encoding="utf-8"
        )
        self.compose = DEVELOPMENT.compose_command(root=self.repo.path)

    def test_lee_el_retenido_con_mosquitto_sub_en_el_contenedor_mqtt(self) -> None:
        command = read_command(DEVELOPMENT, self.repo.path)
        self.assertEqual(command[: len(self.compose)], self.compose)
        self.assertEqual(
            command[len(self.compose) :],
            [
                "exec", "-T", "mqtt", "mosquitto_sub", "-h", "localhost",
                "-t", "ra0/sermo", "-C", "1", "-W", "2", "--retained-only",
            ],
        )  # fmt: skip

    def test_lectura_con_el_runner(self) -> None:
        command = tuple(read_command(DEVELOPMENT, self.repo.path))
        runner = FakeRunner({command: (0, "0\n", "")})
        self.assertIs(
            get_reactor_status(DEVELOPMENT, runner, self.repo.path).state,
            ReactorState.OFF,
        )

    def test_encender_y_apagar_usan_fpga_py_en_el_backend(self) -> None:
        command = fpga_command(DEVELOPMENT, "stop", root=self.repo.path)
        self.assertEqual(command[: len(self.compose)], self.compose)
        self.assertEqual(
            command[len(self.compose) :],
            ["exec", "-T", "backend", "python", "/scripts/mqtt/fpga.py", "stop"],
        )

    def test_encender_sin_nombre_ni_operador(self) -> None:
        self.assertEqual(start_args(), ["start"])
        self.assertEqual(start_args("  ", "\t"), ["start"])

    def test_nombre_y_operador_se_recortan_como_en_el_backend(self) -> None:
        # Un texto pegado enorme haria fallar el exec (E2BIG).
        args = start_args("n" * 200_000, "o" * 200_000)
        self.assertEqual(args, ["start", "--name=" + "n" * 200, "--operator=" + "o" * 120])

    def test_encender_con_nombre_y_operador(self) -> None:
        self.assertEqual(
            start_args(" Práctica Reactores I ", "Dra. Pérez"),
            ["start", "--name=Práctica Reactores I", "--operator=Dra. Pérez"],
        )
        self.assertEqual(start_args(operator="Pérez"), ["start", "--operator=Pérez"])

    def test_los_valores_van_como_argumentos_sin_shell(self) -> None:
        # Un valor que empieza con "-" no se toma como otra opcion, y las
        # comillas o el ";" llegan tal cual: no pasa por un shell.
        self.assertEqual(
            start_args("-x; rm -rf ~", "O'Brien \"Jr\""),
            ["start", "--name=-x; rm -rf ~", "--operator=O'Brien \"Jr\""],
        )

    def test_las_marcas_coinciden_con_lo_que_imprime_fpga_py(self) -> None:
        script = (REPO_ROOT / "scripts/mqtt/fpga.py").read_text(encoding="utf-8")
        self.assertIn(f'print("{DATABASE_HEADER} ', script)
        self.assertIn(f'f"{OPEN_MARK} {{operation.id}} - {{operation.name}}', script)
        self.assertIn(CLOSED_MARK, script)


class DatabaseStateTest(unittest.TestCase):
    RETAINED = "--- Senal en el broker (mensaje retenido) ---\n"

    def test_lee_lo_que_dice_la_base(self) -> None:
        self.assertEqual(database_state(self.RETAINED + "1\n\n" + DB_CLOSED), CLOSED_MARK)
        self.assertEqual(
            database_state(self.RETAINED + "1\n\n" + DB_OPEN),
            f"{OPEN_MARK} 3f1c - Práctica Reactores I",
        )

    def test_un_retenido_con_las_marcas_no_engana(self) -> None:
        # fpga.py imprime el retenido tal cual, antes del estado de la base.
        fake = self.RETAINED + f"x\n{CLOSED_MARK}\n{OPEN_MARK} 1 - y\n\n"
        self.assertIsNone(database_state(fake))
        self.assertIsNone(
            database_state(fake + "--- Estado en la base (lo que hizo el backend) ---\n")
        )
        self.assertEqual(database_state(fake + DB_OPEN), f"{OPEN_MARK} 3f1c - Práctica Reactores I")

    def test_sin_la_base_no_dice_nada(self) -> None:
        self.assertIsNone(database_state(self.RETAINED + "1\n"))
        self.assertIsNone(database_state(""))


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


class ReactorTestCase(unittest.TestCase):
    """Un reactor con un runner falso y un reloj que avanza al esperar."""

    def setUp(self) -> None:
        self.repo = RepoDir(env="FRONTEND_PORT=5173\n")
        self.addCleanup(self.repo.cleanup)
        self.clock = Clock()
        self.events: list[Event] = []

    def fpga(self, *args: str) -> tuple[str, ...]:
        return tuple(fpga_command(DEVELOPMENT, *args, root=self.repo.path))

    def reactor(self, responses: dict) -> tuple[SimulatedReactor, FakeRunner]:
        runner = FakeRunner(responses)
        reactor = SimulatedReactor(
            DEVELOPMENT,
            runner,
            root=self.repo.path,
            sleep=self.clock.sleep,
            clock=self.clock,
            wait_timeout=5,
            wait_poll=1,
        )
        return reactor, runner

    def kinds(self) -> list[tuple[str, EventKind]]:
        return [(e.step.key, e.kind) for e in self.events if e.kind is not EventKind.OUTPUT]


class ReactorTest(ReactorTestCase):
    def test_encender_publica_y_espera_a_que_se_abra_la_operacion(self) -> None:
        reactor, runner = self.reactor(
            {
                self.fpga("start"): (0, "Publicado en 'ra0/sermo': {...}\n", ""),
                self.fpga("status"): [(0, DB_CLOSED, ""), (0, DB_OPEN, "")],
            }
        )
        outcome = reactor.start(self.events.append, name="Práctica", operator="")
        self.assertTrue(outcome.ok)
        self.assertIn(self.fpga("start", "--name=Práctica"), runner.calls)
        self.assertEqual(
            self.kinds(),
            [
                (PUBLISH_ON.key, EventKind.STARTED),
                (PUBLISH_ON.key, EventKind.DONE),
                (WAIT_OPEN.key, EventKind.STARTED),
                (WAIT_OPEN.key, EventKind.DONE),
            ],
        )
        self.assertEqual(self.events[-1].text, "Operación abierta: Práctica Reactores I")
        self.assertEqual(reactor.realtime_url, f"{URL}/realtime")

    def test_apagar_espera_a_que_se_cierre_la_operacion(self) -> None:
        reactor, runner = self.reactor(
            {
                self.fpga("stop"): (0, "", ""),
                self.fpga("status"): [
                    (0, DB_OPEN, ""),
                    (1, "", "base caida"),
                    (0, DB_CLOSED, ""),
                ],
            }
        )
        outcome = reactor.stop(self.events.append)
        self.assertTrue(outcome.ok)
        self.assertIn(self.fpga("stop"), runner.calls)
        self.assertEqual(self.events[-1].step, WAIT_CLOSED)
        self.assertIn("Históricos", self.events[-1].text)

    def test_si_la_operacion_no_se_cierra_a_tiempo_falla(self) -> None:
        reactor, _ = self.reactor(
            {self.fpga("stop"): (0, "", ""), self.fpga("status"): (0, DB_OPEN, "")}
        )
        outcome = reactor.stop(self.events.append)
        self.assertFalse(outcome.ok)
        self.assertEqual(outcome.step, WAIT_CLOSED)
        self.assertIs(outcome.error.kind, ErrorKind.SIMULATED_FPGA)
        self.assertIn("no cerró la operación en 5 s", outcome.error.message)
        # El detalle tiene la ultima respuesta de fpga.py status.
        output = [e.text for e in self.events if e.kind is EventKind.OUTPUT]
        self.assertIn(f"{OPEN_MARK} 3f1c - Práctica Reactores I", output)

    def test_sin_mqtt_en_el_backend_dice_por_que_no_se_abre(self) -> None:
        (self.repo.path / "apps/backend/.env").write_text(
            "MQTT_ENABLED=false\n", encoding="utf-8"
        )
        reactor, _ = self.reactor(
            {self.fpga("start"): (0, "", ""), self.fpga("status"): (0, DB_CLOSED, "")}
        )
        outcome = reactor.start(self.events.append)
        self.assertFalse(outcome.ok)
        self.assertIn("MQTT_ENABLED", outcome.error.message)

    def test_con_el_backend_detenido_lo_dice(self) -> None:
        reactor, runner = self.reactor(
            {self.fpga("start"): (1, "", 'service "backend" is not running\n')}
        )
        outcome = reactor.start(self.events.append)
        self.assertFalse(outcome.ok)
        self.assertEqual(outcome.step, PUBLISH_ON)
        self.assertIn("Levante el SSE", outcome.error.message)
        self.assertFalse(runner.called(self.fpga("status")))

    def test_un_perfil_sin_fpga_simulada_no_tiene_reactor(self) -> None:
        profile = dataclasses.replace(DEVELOPMENT, simulated_fpga=False)
        with self.assertRaises(ValueError):
            SimulatedReactor(profile, FakeRunner())


class FakeStack:
    def __init__(self) -> None:
        self.downs = 0

    def down(self, progress) -> Outcome:
        self.downs += 1
        progress(Event(DOWN, EventKind.STARTED))
        progress(Event(DOWN, EventKind.DONE))
        return Outcome(True, URL)


class StopAndDownTest(ReactorTestCase):
    def test_apaga_y_despues_baja(self) -> None:
        reactor, _ = self.reactor(
            {self.fpga("stop"): (0, "", ""), self.fpga("status"): (0, DB_CLOSED, "")}
        )
        stack = FakeStack()
        outcome = stop_and_down(reactor, stack, self.events.append)  # type: ignore[arg-type]
        self.assertTrue(outcome.ok)
        self.assertEqual(stack.downs, 1)
        self.assertEqual(
            [key for key, kind in self.kinds() if kind is EventKind.DONE],
            [PUBLISH_OFF.key, WAIT_CLOSED.key, DOWN.key],
        )

    def test_si_no_se_cierra_la_operacion_no_baja(self) -> None:
        reactor, _ = self.reactor(
            {self.fpga("stop"): (0, "", ""), self.fpga("status"): (0, DB_OPEN, "")}
        )
        stack = FakeStack()
        outcome = stop_and_down(reactor, stack, self.events.append)  # type: ignore[arg-type]
        self.assertFalse(outcome.ok)
        self.assertEqual(stack.downs, 0)
        self.assertEqual(outcome.step, WAIT_CLOSED)
        self.assertIn("El SSE no se bajó", outcome.error.message)


if __name__ == "__main__":
    unittest.main()
