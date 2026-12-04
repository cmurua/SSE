# Autenticacion del handshake WebSocket (get_current_user_ws) con la sesion
# de servidor. Se prueba por WebSocket contra una app minima y no llamando a
# la funcion suelta, porque el contrato es de protocolo: con que codigo se
# cierra y que el cliente no reciba nada antes.
#
# La sesion es real (Postgres, fixture `db_session`), y la app minima incluye
# el router de auth real: asi se prueba de punta a punta que el logout y el
# Single Logout cortan los WebSockets abiertos de la sesion.
from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI, WebSocket, WebSocketException
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect

from app.config.settings import Settings, get_settings
from app.core.exceptions import SESSION_REQUIRED_DETAIL, websocket_exception_handler
from app.db.session import get_db
from app.domains.audit.models import AuditLog
from app.domains.audit.repository import AuditRepository
from app.domains.audit.service import AuditService
from app.domains.auth.cas import FakeTicketValidator
from app.domains.auth.dependencies import get_auth_service_factory, get_ticket_validator
from app.domains.auth.models import UserSession
from app.domains.auth.repository import SessionRepository
from app.domains.auth.router import router as auth_router
from app.domains.auth.service import AuthService, hash_secret
from app.main import app
from app.websocket import dependencies as ws_dependencies
from app.websocket import sessions
from app.websocket.dependencies import (
    ORIGIN_NOT_ALLOWED_REASON,
    TOO_MANY_CONNECTIONS_REASON,
    CurrentUserWS,
)
from app.websocket.events import WSCloseCode
from app.websocket.sessions import SESSION_CLOSED_REASON
from tests.domains.auth.test_router import single_logout_form
from tests.domains.reactor_state.test_router import wait_until

URL = "/ws"
LOGOUT = "/api/v1/auth/logout"
VALIDATE = "/api/v1/auth/validate"

SERVICE_URL = "https://sse.example.unc.edu.ar"
ORIGIN = SERVICE_URL
SESSION_COOKIE = get_settings().session_cookie_name

RAW = "cookie-de-jperez"
TICKET = "ST-1-abcdef"
IDLE = timedelta(minutes=get_settings().session_idle_minutes)
SESSION_IDLE = "session_idle"


class RecordingApp:
    """Envoltorio ASGI que anota que mensajes manda el servidor.

    Hace falta porque el TestClient informa el codigo de cierre incluso si el
    servidor cerro SIN aceptar, cuando un servidor real responderia HTTP 403 y
    el codigo se perderia. Mirar los mensajes ASGI es la unica forma de
    verificar que el cliente real va a recibir el codigo.
    """

    def __init__(self, app) -> None:
        self.app = app
        self.sent: list[str] = []

    async def __call__(self, scope, receive, send):
        async def recording_send(message):
            if scope["type"] == "websocket":
                self.sent.append(message["type"])
            await send(message)

        await self.app(scope, receive, recording_send)


@pytest.fixture
def settings() -> Settings:
    return get_settings().model_copy(
        update={"cas_service_url": SERVICE_URL, "session_cookie_secure": False}
    )


@pytest.fixture
def executed() -> list[str]:
    """Usuarios con los que llego a correr el endpoint."""
    return []


@pytest.fixture
def recorder(executed, db_session: Session, settings: Settings) -> RecordingApp:
    test_app = FastAPI()
    test_app.add_exception_handler(WebSocketException, websocket_exception_handler)
    test_app.include_router(auth_router, prefix="/api/v1/auth")

    @test_app.websocket(URL)
    async def protected(websocket: WebSocket, user: CurrentUserWS):
        executed.append(user.id)
        await websocket.accept()
        await websocket.send_json({"id": user.id})
        while (await websocket.receive())["type"] != "websocket.disconnect":
            pass

    # Una sola conexion de base para todo el test (la de `db_session`): los
    # vigilantes, que consultan desde hilos, se turnan para usarla. En la app
    # cada consulta abre su propia sesion de base.
    lock = threading.Lock()

    @contextmanager
    def open_service() -> Iterator[AuthService]:
        with lock:
            yield AuthService(
                FakeTicketValidator({}),
                SessionRepository(db_session),
                AuditService(AuditRepository(db_session)),
                settings,
            )

    test_app.dependency_overrides[get_db] = lambda: db_session
    test_app.dependency_overrides[get_settings] = lambda: settings
    test_app.dependency_overrides[get_ticket_validator] = lambda: FakeTicketValidator({})
    test_app.dependency_overrides[get_auth_service_factory] = lambda: open_service
    return RecordingApp(test_app)


@pytest.fixture
def client(recorder) -> Iterator[TestClient]:
    # Con `with`: un solo event loop para los WebSocket y los requests. Sin
    # el, cada conexion corre en su propio loop y el logout tendria que
    # cerrar sockets de otro.
    with TestClient(recorder, follow_redirects=False) as client:
        yield client


def add_session(
    db_session: Session,
    raw: str = RAW,
    *,
    ticket: str = TICKET,
    expires_in: timedelta = timedelta(hours=12),
    idle_in: timedelta | None = None,
) -> str:
    """Crea la sesion en la base y devuelve su id.

    Con `idle_in`, la ultima actividad queda tal que la sesion vence por
    inactividad en ese tiempo (negativo: ya vencida).
    """
    now = datetime.now(UTC)
    if idle_in is not None:
        now = now - IDLE + idle_in
    SessionRepository(db_session).create(
        session_hash=hash_secret(raw),
        user_id="5f1a2b3c",
        cas_user="jperez",
        names="Juan",
        last_names="Perez",
        service_ticket_hash=hash_secret(ticket),
        ip_address="10.0.0.1",
        now=now,
        expires_at=now + expires_in,
    )
    return hash_secret(raw)


def browser(raw: str | None = RAW, origin: str | None = ORIGIN) -> dict[str, str]:
    """Headers del handshake de un navegador en el SPA."""
    headers = {}
    if raw is not None:
        headers["Cookie"] = f"{SESSION_COOKIE}={raw}"
    if origin is not None:
        headers["Origin"] = origin
    return headers


def connect_and_expect_close(client: TestClient, url: str = URL, **kwargs) -> WebSocketDisconnect:
    with (
        pytest.raises(WebSocketDisconnect) as closed,
        client.websocket_connect(url, **kwargs) as websocket,
    ):
        websocket.receive_json()
    return closed.value


def expect_close(websocket) -> WebSocketDisconnect:
    with pytest.raises(WebSocketDisconnect) as closed:
        websocket.receive_json()
    return closed.value


def rows(db_session: Session) -> list[UserSession]:
    db_session.expire_all()
    return list(db_session.scalars(select(UserSession)))


def audit_entries(db_session: Session) -> list[tuple]:
    db_session.expire_all()
    return [
        (row.user, row.ip_address, row.action, row.detail)
        for row in db_session.scalars(select(AuditLog).order_by(AuditLog.id))
    ]


# --- Conexion aceptada -------------------------------------------------------


def test_con_sesion_valida_y_el_origen_del_sse_acepta(client: TestClient, db_session: Session):
    session_id = add_session(db_session)

    with client.websocket_connect(URL, headers=browser()) as websocket:
        assert websocket.receive_json() == {"id": "5f1a2b3c"}
        # Queda registrada para que el logout la pueda cortar...
        assert sessions.open_count(session_id) == 1

    # ...y sale del registro cuando el cliente se va.
    assert sessions.open_count(session_id) == 0


# --- Conexion rechazada ------------------------------------------------------


def test_sin_cookie_se_rechaza_antes_de_recibir_cualquier_dato(
    client: TestClient, recorder: RecordingApp, executed: list[str]
):
    closed = connect_and_expect_close(client, headers=browser(raw=None))

    assert closed.code == WSCloseCode.POLICY_VIOLATION
    assert closed.reason == SESSION_REQUIRED_DETAIL
    # El endpoint no llego a correr...
    assert executed == []
    # ...y el servidor no mando ningun dato: solo el accept (para que el
    # codigo llegue al navegador en vez de un 403 opaco) y el cierre.
    assert recorder.sent == ["websocket.accept", "websocket.close"]


def test_cookie_vacia_cuenta_como_ausente(client: TestClient):
    closed = connect_and_expect_close(client, headers=browser(raw=""))

    assert closed.code == WSCloseCode.POLICY_VIOLATION
    assert closed.reason == SESSION_REQUIRED_DETAIL


def test_cookie_que_no_es_una_sesion_cierra_con_1008(client: TestClient, executed: list[str]):
    closed = connect_and_expect_close(client, headers=browser(raw="inventada"))

    assert closed.code == WSCloseCode.POLICY_VIOLATION
    assert closed.reason == SESSION_REQUIRED_DETAIL
    assert executed == []


def test_sesion_vencida_cierra_con_1008(client: TestClient, db_session: Session):
    add_session(db_session, expires_in=timedelta(seconds=-1))

    closed = connect_and_expect_close(client, headers=browser())

    assert closed.code == WSCloseCode.POLICY_VIOLATION
    assert closed.reason == SESSION_REQUIRED_DETAIL
    # Y se borra, como en REST.
    assert rows(db_session) == []


def test_sesion_inactiva_cierra_con_1008_session_idle(
    client: TestClient, db_session: Session, executed: list[str]
):
    add_session(db_session, idle_in=timedelta(seconds=-1))

    closed = connect_and_expect_close(client, headers=browser())

    assert closed.code == WSCloseCode.POLICY_VIOLATION
    # El unico motivo que lee el cliente: hace el cierre por inactividad.
    assert closed.reason == SESSION_IDLE
    assert executed == []
    assert rows(db_session) == []
    # Con la IP de quien abrio el WebSocket.
    assert audit_entries(db_session) == [("5f1a2b3c", "testclient", "logout", "idle")]


@pytest.mark.parametrize(
    "origin",
    [
        "https://otro-sistema.unc.edu.ar",
        # Mismo host, otro esquema u otro puerto: otro origen.
        "http://sse.example.unc.edu.ar",
        "https://sse.example.unc.edu.ar:8443",
        "null",
    ],
)
def test_origen_ajeno_cierra_con_1008_aunque_la_sesion_sea_valida(
    client: TestClient, db_session: Session, executed: list[str], origin: str
):
    """Cross-Site WebSocket Hijacking: una pagina de otro sitio abre el
    WebSocket y el navegador le agrega la cookie de sesion igual."""
    add_session(db_session)

    closed = connect_and_expect_close(client, headers=browser(origin=origin))

    assert closed.code == WSCloseCode.POLICY_VIOLATION
    assert closed.reason == ORIGIN_NOT_ALLOWED_REASON
    assert executed == []


def test_sin_origin_cierra_con_1008(client: TestClient, db_session: Session):
    add_session(db_session)

    closed = connect_and_expect_close(client, headers=browser(origin=None))

    assert closed.code == WSCloseCode.POLICY_VIOLATION
    assert closed.reason == ORIGIN_NOT_ALLOWED_REASON


# --- Cierre con la conexion abierta ------------------------------------------


def test_el_logout_corta_los_websockets_de_la_sesion(client: TestClient, db_session: Session):
    session_id = add_session(db_session)

    with (
        client.websocket_connect(URL, headers=browser()) as primera,
        client.websocket_connect(URL, headers=browser()) as segunda,
    ):
        primera.receive_json()
        segunda.receive_json()

        client.get(LOGOUT, headers=browser())

        for websocket in (primera, segunda):
            closed = expect_close(websocket)
            assert closed.code == WSCloseCode.POLICY_VIOLATION
            assert closed.reason == SESSION_CLOSED_REASON

    assert sessions.open_count(session_id) == 0


def test_el_logout_no_corta_los_websockets_de_otra_sesion(
    client: TestClient, db_session: Session
):
    add_session(db_session)
    other = add_session(db_session, "cookie-de-otra-persona", ticket="ST-2-otro")

    with client.websocket_connect(URL, headers=browser("cookie-de-otra-persona")) as websocket:
        websocket.receive_json()

        client.get(LOGOUT, headers=browser())

        # El logout ya termino de cerrar los de su sesion cuando responde.
        assert sessions.open_count(other) == 1


def test_el_single_logout_corta_los_websockets_de_la_sesion(
    client: TestClient, db_session: Session
):
    add_session(db_session)

    with client.websocket_connect(URL, headers=browser()) as websocket:
        websocket.receive_json()

        response = client.post(VALIDATE, data=single_logout_form(TICKET))
        assert response.status_code == 200

        closed = expect_close(websocket)

    assert closed.code == WSCloseCode.POLICY_VIOLATION
    assert closed.reason == SESSION_CLOSED_REASON


def test_cierra_la_conexion_cuando_vence_la_sesion(client: TestClient, db_session: Session):
    """Un WebSocket dura horas con un solo handshake: sin el vigilante, una
    sesion vencida seguiria recibiendo datos. El vencimiento por inactividad
    usa el mismo camino (AuthService.session_deadline, ver test_service.py)."""
    session_id = add_session(db_session, expires_in=timedelta(seconds=1))

    with client.websocket_connect(URL, headers=browser()) as websocket:
        websocket.receive_json()

        closed = expect_close(websocket)

    assert closed.code == WSCloseCode.POLICY_VIOLATION
    assert closed.reason == SESSION_REQUIRED_DETAIL
    # La sesion vencida se borra y la conexion sale del registro.
    assert rows(db_session) == []
    wait_until(lambda: sessions.open_count(session_id) == 0)


def test_cierra_la_conexion_abierta_cuando_vence_la_inactividad(
    client: TestClient, db_session: Session
):
    """Mirar Tiempo Real no hace requests: si nadie avisa actividad, el
    vigilante corta la conexion al vencer la inactividad."""
    session_id = add_session(db_session, idle_in=timedelta(seconds=1))

    with client.websocket_connect(URL, headers=browser()) as websocket:
        websocket.receive_json()

        closed = expect_close(websocket)

    assert closed.code == WSCloseCode.POLICY_VIOLATION
    assert closed.reason == SESSION_IDLE
    assert rows(db_session) == []
    assert audit_entries(db_session) == [("5f1a2b3c", "testclient", "logout", "idle")]
    wait_until(lambda: sessions.open_count(session_id) == 0)


def test_con_dos_pestanas_las_dos_cierran_con_session_idle(
    client: TestClient, db_session: Session
):
    """Los dos vigilantes despiertan a la vez. El primero borra la sesion; el
    segundo ya no la encuentra, y tiene que cerrar igual con `session_idle`:
    con otro motivo, esa pestana volveria al login sin cerrar CAS."""
    add_session(db_session, idle_in=timedelta(seconds=1))

    with (
        client.websocket_connect(URL, headers=browser()) as first,
        client.websocket_connect(URL, headers=browser()) as second,
    ):
        first.receive_json()
        second.receive_json()

        closed = [expect_close(first), expect_close(second)]

    assert [c.reason for c in closed] == [SESSION_IDLE, SESSION_IDLE]
    # Una sola fila: la del vigilante que la borro.
    assert len(audit_entries(db_session)) == 1


def test_la_actividad_corre_el_vencimiento_del_vigilante(
    client: TestClient, db_session: Session
):
    """El vigilante despierta al vencimiento que leyo, vuelve a consultar y
    sigue durmiendo si POST /auth/activity lo corrio."""
    session_id = add_session(db_session, idle_in=timedelta(seconds=1))

    with client.websocket_connect(URL, headers=browser()) as websocket:
        websocket.receive_json()
        SessionRepository(db_session).touch(session_id, datetime.now(UTC))

        # Pasado el vencimiento original, sigue abierta.
        time.sleep(2.5)
        assert sessions.open_count(session_id) == 1
        assert len(rows(db_session)) == 1


def test_despues_de_una_falla_de_la_base_sigue_sabiendo_que_vencia_por_inactividad(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
):
    """La consulta falla una vez y, mientras tanto, otra pestana borra la
    sesion por inactividad. Al reintentar ya no la encuentra: tiene que cerrar
    con `session_idle` por el ultimo vencimiento que leyo, no por el del
    reintento."""
    monkeypatch.setattr(ws_dependencies, "DB_RETRY_SECONDS", 1.5)
    session_id = add_session(db_session, idle_in=timedelta(seconds=1))
    original = AuthService.session_deadline
    calls = 0

    def flaky(self, *args, **kwargs):
        nonlocal calls
        calls += 1
        # La 1ra es la del handshake; la 2da, la del vigilante al despertar.
        if calls == 2:
            SessionRepository(db_session).delete(session_id)
            raise OperationalError("SELECT user_sessions", {}, Exception("base caida"))
        return original(self, *args, **kwargs)

    monkeypatch.setattr(AuthService, "session_deadline", flaky)

    with client.websocket_connect(URL, headers=browser()) as websocket:
        websocket.receive_json()

        closed = expect_close(websocket)

    assert calls == 3
    assert closed.reason == SESSION_IDLE


async def test_cerrar_un_socket_muerto_no_deja_una_excepcion_suelta():
    """Cliente que se corto sin que el endpoint se enterara (uno que solo
    publica y no lee): cerrar el socket falla. El cierre tiene que terminar
    limpio; si no, la tarea del vigilante muere con una excepcion que nadie
    recoge y asyncio la reporta en el log."""

    class DeadWebSocket:
        async def close(self, code: int = 1000, reason: str | None = None) -> None:
            raise WebSocketDisconnect(code=1006)

    dead = DeadWebSocket()
    sessions.register("sesion-muerta", dead)

    await sessions.close_session_sockets("sesion-muerta")

    assert sessions.open_count("sesion-muerta") == 0


# --- Endpoints reales --------------------------------------------------------


@pytest.mark.parametrize("url", ["/api/v1/reactor-state/ws", "/api/v1/realtime/ws"])
def test_los_websocket_reales_exigen_sesion(url: str):
    """Sin cookie se cierra con 1008 y no se llega al endpoint. Se usa la
    app real para cubrir tambien el handler registrado en app/main.py."""
    origin = get_settings().allowed_origin

    closed = connect_and_expect_close(TestClient(app), url, headers={"Origin": origin})

    assert closed.code == WSCloseCode.POLICY_VIOLATION
    assert closed.reason == SESSION_REQUIRED_DETAIL


@pytest.mark.parametrize("url", ["/api/v1/reactor-state/ws", "/api/v1/realtime/ws"])
def test_los_websocket_reales_exigen_el_origen_del_sse(url: str):
    closed = connect_and_expect_close(
        TestClient(app), url, headers={"Origin": "https://otro-sistema.unc.edu.ar"}
    )

    assert closed.code == WSCloseCode.POLICY_VIOLATION
    assert closed.reason == ORIGIN_NOT_ALLOWED_REASON


# --- Tope de conexiones por sesion ---------------------------------------------


def test_pasado_el_tope_de_conexiones_por_sesion_cierra_con_1013(
    client: TestClient, db_session: Session, settings: Settings, recorder: RecordingApp
):
    # Sin tope, una sesion podia abrir cientos de conexiones, cada una con su
    # vigilante. 1013 y no 1008: la sesion sigue valiendo y el cliente
    # reintenta con backoff, en vez de volver al login.
    settings.ws_max_connections_per_session = 2
    session_id = add_session(db_session)
    otra = add_session(db_session, "otra-cookie", ticket="ST-otro")

    with (
        client.websocket_connect(URL, headers=browser()) as primera,
        client.websocket_connect(URL, headers=browser()) as segunda,
    ):
        primera.receive_json()
        segunda.receive_json()

        recorder.sent.clear()
        closed = connect_and_expect_close(client, headers=browser())
        assert closed.code == WSCloseCode.TRY_AGAIN_LATER
        assert closed.reason == TOO_MANY_CONNECTIONS_REASON
        # El cliente real recibe el codigo: se acepto antes de cerrar.
        assert recorder.sent[0] == "websocket.accept"
        assert sessions.open_count(session_id) == 2

        # El tope es por sesion: otra sesion entra.
        with client.websocket_connect(URL, headers=browser("otra-cookie")) as tercera:
            assert tercera.receive_json() == {"id": "5f1a2b3c"}
        assert sessions.open_count(otra) == 0

    # Al cerrar una, se libera el lugar.
    with client.websocket_connect(URL, headers=browser()) as nueva:
        nueva.receive_json()
