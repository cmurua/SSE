from __future__ import annotations

import dataclasses
import unittest

from sse_launcher.fpga import (
    PUBLISH_OFF,
    PUBLISH_ON,
    STACK_DOWN_MESSAGE,
    WAIT_CLOSED,
    WAIT_OPEN,
    ReactorState,
    ReactorStatus,
    unknown,
)
from sse_launcher.profiles import DEVELOPMENT
from sse_launcher.stack import (
    BACKEND,
    CONFIGURATION,
    CONTAINERS,
    DOWN,
    REQUIREMENTS,
    UP_STEPS,
    ErrorKind,
    Event,
    EventKind,
    Outcome,
    StackError,
)
from sse_launcher.status import StackState, StackStatus, get_status
from sse_launcher.view_model import (
    REACTOR_NOTICE,
    REACTOR_TITLE,
    UNEXPECTED_ERROR,
    Action,
    OperationProgress,
    StepState,
    Tone,
    WindowView,
    closing_warning,
    down_needs_confirmation,
    reactor_view,
    window_view,
)

from .support import (
    DAEMON_DOWN,
    FakeRunner,
    RepoDir,
    docker_runner,
    fixture,
)

URL = "http://localhost:5173"


class WindowViewTest(unittest.TestCase):
    """Un caso por estado del stack, con salidas grabadas de docker compose ps."""

    def setUp(self) -> None:
        self.repo = RepoDir(env="FRONTEND_PORT=5173\n")
        self.addCleanup(self.repo.cleanup)

    def status(self, runner: FakeRunner, *, frontend_responds: bool = True) -> StackStatus:
        return get_status(
            DEVELOPMENT,
            runner,
            root=self.repo.path,
            http_probe=lambda url: frontend_responds,
        )

    def view(self, runner: FakeRunner, **kwargs: object) -> WindowView:
        status = self.status(runner)
        return window_view(DEVELOPMENT, status, **kwargs)  # type: ignore[arg-type]

    def assertState(self, view: WindowView, state: StackState) -> None:
        # Nunca solo color: el estado se lee en el texto.
        self.assertEqual(view.title, state.label)
        self.assertTrue(view.symbol)
        self.assertTrue(view.message)

    def test_abajo_ofrece_levantar(self) -> None:
        view = self.view(docker_runner(fixture("ps_abajo.jsonl")))
        self.assertState(view, StackState.DOWN)
        self.assertEqual(view.tone, Tone.NEUTRAL)
        self.assertEqual(view.actions, (Action.UP,))
        self.assertTrue(view.actions_enabled)
        self.assertFalse(view.open_enabled)

    def test_levantado_ofrece_bajar_y_abrir(self) -> None:
        view = self.view(docker_runner(fixture("ps_levantado.jsonl")))
        self.assertState(view, StackState.UP)
        self.assertEqual(view.tone, Tone.OK)
        self.assertEqual(view.actions, (Action.DOWN,))
        self.assertTrue(view.actions_enabled)
        self.assertTrue(view.open_enabled)
        self.assertEqual(view.url, URL)

    def test_parcial_ofrece_levantar_y_al_lado_bajar(self) -> None:
        view = self.view(docker_runner(fixture("ps_parcial.jsonl")))
        self.assertState(view, StackState.PARTIAL)
        self.assertEqual(view.tone, Tone.WARNING)
        self.assertEqual(view.actions, (Action.UP, Action.DOWN))
        self.assertFalse(view.open_enabled)

    def test_con_errores_ofrece_levantar_y_al_lado_bajar(self) -> None:
        view = self.view(docker_runner(fixture("ps_backend_unhealthy.jsonl")))
        self.assertState(view, StackState.ERROR)
        self.assertEqual(view.tone, Tone.ERROR)
        self.assertEqual(view.actions, (Action.UP, Action.DOWN))
        self.assertFalse(view.open_enabled)

    def test_iniciando_ofrece_levantar_y_al_lado_bajar(self) -> None:
        view = self.view(docker_runner(fixture("ps_iniciando.jsonl")))
        self.assertState(view, StackState.STARTING)
        self.assertEqual(view.tone, Tone.WORKING)
        self.assertEqual(view.actions, (Action.UP, Action.DOWN))
        self.assertFalse(view.open_enabled)

    def test_docker_apagado_ofrece_levantar_que_lo_arranca(self) -> None:
        runner = docker_runner(daemon=(1, "", DAEMON_DOWN))
        view = self.view(runner)
        self.assertState(view, StackState.DOCKER_UNAVAILABLE)
        self.assertEqual(view.tone, Tone.ERROR)
        self.assertEqual(view.actions, (Action.UP,))
        self.assertTrue(view.actions_enabled)
        self.assertFalse(view.open_enabled)
        self.assertIn("«Levantar» lo arranca", view.message)
        self.assertEqual(view.notes, ())
        self.assertIn("docker version", view.detail)

    def test_docker_no_instalado_dice_que_hacer(self) -> None:
        view = self.view(FakeRunner())
        self.assertState(view, StackState.DOCKER_UNAVAILABLE)
        self.assertEqual(view.actions, (Action.UP,))
        self.assertEqual(len(view.notes), 1)
        self.assertIn("Docker no está instalado", view.notes[0])

    def test_no_se_pudo_consultar_ofrece_levantar_y_muestra_el_error(self) -> None:
        runner = docker_runner(ps=(1, "", "error while interpolating services\n"))
        view = self.view(runner)
        self.assertState(view, StackState.UNKNOWN)
        self.assertEqual(view.tone, Tone.ERROR)
        self.assertEqual(view.actions, (Action.UP,))
        self.assertTrue(view.actions_enabled)
        self.assertFalse(view.open_enabled)
        self.assertIn("error while interpolating", view.detail)

    def test_cada_estado_tiene_su_texto_y_botones(self) -> None:
        # Si se suma un estado al nucleo, la ventana tiene que saber mostrarlo.
        from sse_launcher import view_model

        self.assertEqual(set(view_model._STATE_LOOK), set(StackState))

    def test_los_servicios_muestran_su_estado_con_texto(self) -> None:
        view = self.view(docker_runner(fixture("ps_parcial.jsonl")))
        names = [row.name for row in view.services]
        self.assertEqual(names, [s.display_name for s in DEVELOPMENT.services])
        for row in view.services:
            self.assertTrue(row.state)
            self.assertTrue(row.symbol)
        self.assertEqual(
            {row.state for row in view.services}, {"Funcionando", "Detenido"}
        )

    # --- Operacion en curso --------------------------------------------------

    def test_operacion_en_curso_deshabilita_todos_los_botones(self) -> None:
        for action, title in ((Action.UP, "Levantando…"), (Action.DOWN, "Bajando…")):
            with self.subTest(action=action):
                view = self.view(
                    docker_runner(fixture("ps_levantado.jsonl")), running=action
                )
                self.assertEqual(view.title, title)
                self.assertEqual(view.tone, Tone.WORKING)
                self.assertFalse(view.actions_enabled)
                self.assertFalse(view.open_enabled)
                # Los botones no cambian mientras dura la operacion.
                self.assertEqual(view.actions, (Action.DOWN,))

    def test_antes_de_la_primera_consulta_no_hay_botones_habilitados(self) -> None:
        view = window_view(DEVELOPMENT, None)
        self.assertEqual(view.title, "Consultando…")
        self.assertFalse(view.actions_enabled)
        self.assertFalse(view.open_enabled)
        self.assertEqual(len(view.services), len(DEVELOPMENT.services))


class OperationProgressTest(unittest.TestCase):
    def test_empieza_con_todos_los_pasos_pendientes(self) -> None:
        progress = OperationProgress(Action.UP)
        self.assertEqual(len(progress.steps), len(UP_STEPS))
        self.assertEqual({row.state for row in progress.steps}, {StepState.PENDING})
        self.assertEqual(progress.summary[0], "Levantando…")

    def test_cada_paso_lleva_su_marca(self) -> None:
        progress = OperationProgress(Action.UP)
        progress.apply(Event(REQUIREMENTS, EventKind.STARTED))
        progress.apply(Event(REQUIREMENTS, EventKind.DONE, "Docker arrancó."))
        progress.apply(Event(CONFIGURATION, EventKind.STARTED))
        self.assertEqual(
            progress.summary[0], f"Paso 2 de {len(UP_STEPS)}: {CONFIGURATION.title}"
        )
        rows = {row.title: row for row in progress.steps}
        self.assertEqual(rows[REQUIREMENTS.title].state, StepState.DONE)
        self.assertEqual(rows[REQUIREMENTS.title].note, "Docker arrancó.")
        self.assertEqual(rows[CONFIGURATION.title].state, StepState.RUNNING)
        self.assertEqual(rows[CONTAINERS.title].state, StepState.PENDING)

    def test_la_salida_de_los_comandos_va_al_detalle(self) -> None:
        progress = OperationProgress(Action.UP)
        progress.apply(Event(CONTAINERS, EventKind.STARTED))
        progress.apply(Event(CONTAINERS, EventKind.OUTPUT, "$ docker compose up -d"))
        progress.apply(Event(CONTAINERS, EventKind.DONE))
        self.assertEqual(
            progress.detail_lines,
            [
                "==> Levantar los contenedores",
                "    $ docker compose up -d",
                "  ✓ Listo.",
            ],
        )

    def test_si_algo_falla_el_mensaje_simple_va_arriba(self) -> None:
        progress = OperationProgress(Action.UP)
        message = "El servidor no respondió a tiempo."
        progress.apply(Event(BACKEND, EventKind.STARTED))
        progress.apply(Event(BACKEND, EventKind.FAILED, message))
        progress.finish(
            Outcome(False, URL, StackError(ErrorKind.NOT_RESPONDING, message), BACKEND)
        )
        title, text, tone = progress.summary
        self.assertEqual(title, "Falló «Esperar al servidor»")
        self.assertEqual(text, message)
        self.assertEqual(tone, Tone.ERROR)
        rows = {row.title: row.state for row in progress.steps}
        self.assertEqual(rows[BACKEND.title], StepState.FAILED)

    def test_bajar_bien_dice_que_los_datos_se_conservan(self) -> None:
        progress = OperationProgress(Action.DOWN)
        self.assertEqual([row.title for row in progress.steps], [DOWN.title])
        progress.apply(Event(DOWN, EventKind.STARTED))
        progress.apply(Event(DOWN, EventKind.DONE))
        progress.finish(Outcome(True, URL))
        title, text, tone = progress.summary
        self.assertIn("datos se conservan", title)
        self.assertEqual(tone, Tone.OK)

    def test_un_error_inesperado_marca_el_paso_y_guarda_el_traceback(self) -> None:
        progress = OperationProgress(Action.UP)
        progress.apply(Event(CONTAINERS, EventKind.STARTED))
        progress.crash("Traceback (most recent call last):\nRuntimeError: boom\n")
        rows = {row.title: row.state for row in progress.steps}
        self.assertEqual(rows[CONTAINERS.title], StepState.FAILED)
        self.assertEqual(progress.summary[1], UNEXPECTED_ERROR)
        self.assertEqual(progress.detail_lines[-1], "RuntimeError: boom")


class ReactorViewTest(unittest.TestCase):
    """Que boton corresponde a cada estado del reactor y del stack."""

    def setUp(self) -> None:
        self.repo = RepoDir(env="FRONTEND_PORT=5173\n")
        self.addCleanup(self.repo.cleanup)

    def status(self, name: str) -> StackStatus:
        return get_status(
            DEVELOPMENT,
            docker_runner(fixture(name)),
            root=self.repo.path,
            http_probe=lambda url: True,
        )

    def test_un_perfil_sin_fpga_simulada_no_tiene_la_seccion(self) -> None:
        profile = dataclasses.replace(DEVELOPMENT, simulated_fpga=False)
        status = self.status("ps_levantado.jsonl")
        reactor = ReactorStatus(ReactorState.ON)
        self.assertIsNone(reactor_view(profile, status, reactor))

    def test_la_seccion_aclara_que_es_una_simulacion(self) -> None:
        self.assertEqual(REACTOR_TITLE, "Reactor simulado")
        self.assertIn("No controla el reactor real", REACTOR_NOTICE)

    def test_boton_segun_el_estado_con_el_stack_levantado(self) -> None:
        up = self.status("ps_levantado.jsonl")
        cases = {
            ReactorState.ON: Action.FPGA_STOP,
            ReactorState.OFF: Action.FPGA_START,
            ReactorState.NO_SIGNAL: Action.FPGA_START,
            # La señal no se pudo leer o interpretar: encender la reemplaza.
            ReactorState.UNKNOWN: Action.FPGA_START,
        }
        for state, action in cases.items():
            with self.subTest(state=state):
                view = reactor_view(DEVELOPMENT, up, ReactorStatus(state))
                self.assertEqual(view.state, state.label)
                self.assertTrue(view.symbol)
                self.assertEqual(view.action, action)
                self.assertTrue(view.action_enabled)
                self.assertEqual(view.fields_visible, action is Action.FPGA_START)
                # "Ver tiempo real" solo con el reactor encendido.
                self.assertEqual(view.realtime_visible, state is ReactorState.ON)

    def test_encendido_muestra_el_ensayo_y_el_tiempo_real(self) -> None:
        reactor = ReactorStatus(ReactorState.ON, name="Práctica", operator="Dra. Pérez")
        view = reactor_view(DEVELOPMENT, self.status("ps_levantado.jsonl"), reactor)
        self.assertEqual(view.info, ("Nombre del ensayo: Práctica", "Operador: Dra. Pérez"))
        self.assertEqual(view.realtime_url, f"{URL}/realtime")
        self.assertEqual(view.tone, Tone.OK)

    def test_sin_el_stack_levantado_el_boton_esta_deshabilitado(self) -> None:
        for fixture_name in ("ps_abajo.jsonl", "ps_parcial.jsonl"):
            with self.subTest(fixture_name):
                status = self.status(fixture_name)
                view = reactor_view(DEVELOPMENT, status, unknown(STACK_DOWN_MESSAGE))
                self.assertEqual(view.state, "Desconocido")
                self.assertEqual(view.message, STACK_DOWN_MESSAGE)
                self.assertEqual(view.action, Action.FPGA_START)
                self.assertFalse(view.action_enabled)
                self.assertFalse(view.fields_visible)
                self.assertFalse(view.realtime_visible)
        # Encendido con el stack a medias: no se puede apagar ni ver el tiempo real.
        view = reactor_view(
            DEVELOPMENT, self.status("ps_parcial.jsonl"), ReactorStatus(ReactorState.ON)
        )
        self.assertEqual(view.action, Action.FPGA_STOP)
        self.assertFalse(view.action_enabled)
        self.assertFalse(view.realtime_visible)

    def test_con_otra_operacion_en_curso_el_boton_esta_deshabilitado(self) -> None:
        up = self.status("ps_levantado.jsonl")
        for running in Action:
            with self.subTest(running=running):
                view = reactor_view(
                    DEVELOPMENT, up, ReactorStatus(ReactorState.OFF), running
                )
                self.assertFalse(view.action_enabled)

    def test_antes_de_la_primera_consulta(self) -> None:
        view = reactor_view(DEVELOPMENT, None, None)
        self.assertEqual(view.state, "Consultando…")
        self.assertFalse(view.action_enabled)
        view = reactor_view(DEVELOPMENT, self.status("ps_levantado.jsonl"), None)
        self.assertFalse(view.action_enabled)

    def test_confirmar_al_bajar_solo_con_el_reactor_encendido(self) -> None:
        self.assertTrue(down_needs_confirmation(ReactorStatus(ReactorState.ON)))
        for state in (ReactorState.OFF, ReactorState.NO_SIGNAL, ReactorState.UNKNOWN):
            self.assertFalse(down_needs_confirmation(ReactorStatus(state)), state)
        self.assertFalse(down_needs_confirmation(None))

    def test_mientras_corre_una_operacion_del_reactor_el_estado_general_lo_dice(self) -> None:
        view = window_view(
            DEVELOPMENT, self.status("ps_levantado.jsonl"), running=Action.FPGA_START
        )
        self.assertEqual(view.title, "Encendiendo el reactor simulado…")
        self.assertFalse(view.actions_enabled)

    def test_cerrar_durante_cada_operacion_avisa_que_hacer(self) -> None:
        for action in Action:
            with self.subTest(action=action):
                self.assertTrue(closing_warning(action).startswith("Se está "))
        self.assertIn("«Levantar» completa", closing_warning(Action.STOP_AND_DOWN))
        self.assertIn("«Reactor simulado»", closing_warning(Action.FPGA_START))


class ReactorProgressTest(unittest.TestCase):
    def test_encender(self) -> None:
        progress = OperationProgress(Action.FPGA_START)
        self.assertEqual(
            [row.title for row in progress.steps], [PUBLISH_ON.title, WAIT_OPEN.title]
        )
        progress.finish(Outcome(True, URL))
        self.assertIn("«Ver tiempo real»", progress.summary[0])

    def test_apagar_y_bajar_tiene_los_pasos_de_los_dos(self) -> None:
        progress = OperationProgress(Action.STOP_AND_DOWN)
        self.assertEqual(
            [row.title for row in progress.steps],
            [PUBLISH_OFF.title, WAIT_CLOSED.title, DOWN.title],
        )
        progress.finish(Outcome(True, URL))
        self.assertIn("Históricos", progress.summary[0])
        self.assertIn("SSE está abajo", progress.summary[0])

    def test_si_falla_dice_que_paso(self) -> None:
        progress = OperationProgress(Action.FPGA_STOP)
        message = "El servidor no cerró la operación en 30 s."
        progress.finish(
            Outcome(False, URL, StackError(ErrorKind.SIMULATED_FPGA, message), WAIT_CLOSED)
        )
        self.assertEqual(
            progress.summary,
            (f"Falló «{WAIT_CLOSED.title}»", message, Tone.ERROR),
        )


if __name__ == "__main__":
    unittest.main()
