# Los endpoints de /auth de punta a punta: la sesion se abre de verdad en
# Postgres (fixture `db_session`) y CAS se reemplaza con FakeTicketValidator.
# Lo que se prueba es el contrato con el navegador -- a donde redirige cada
# caso y con que cookies -- y con CAS en el Single Logout. Al final, que cada
# acceso quede en `audit_logs` (criterio de aceptacion de la tarea 1.10).
#
# Que el logout y el Single Logout corten los WebSocket abiertos se prueba en
# tests/websocket/test_dependencies.py.
from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from http.cookies import Morsel, SimpleCookie
from urllib.parse import quote

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config.settings import Settings, get_settings
from app.core.exceptions import CasUnavailableError
from app.db.session import get_db
from app.domains.audit.models import AuditLog
from app.domains.audit.repository import AuditRepository
from app.domains.auth.cas import CasIdentity
from app.domains.auth.dependencies import get_ticket_validator
from app.domains.auth.models import UserSession
from app.domains.auth.router import LOGOUT_REQUEST_MAX_BYTES
from app.domains.auth.service import hash_secret
from app.main import app
from tests.domains.auth.test_cas_validator import logout_request
from tests.sessions import AJAX_HEADERS

LOGIN = "/api/v1/auth/login"
VALIDATE = "/api/v1/auth/validate"
ME = "/api/v1/auth/me"
ACTIVITY = "/api/v1/auth/activity"
LOGOUT = "/api/v1/auth/logout"

CAS_URL = "https://cas.example.unc.edu.ar"
SERVICE_URL = "https://sse.example.unc.edu.ar"
VALIDATE_URL = f"{SERVICE_URL}/api/v1/auth/validate"

# El de la configuracion, no uno fijo: get_current_user lo toma de ahi al
# importar (APIKeyCookie), y un SESSION_COOKIE_NAME distinto en el .env no
# tiene por que romper los tests.
SESSION_COOKIE = get_settings().session_cookie_name
RETURN_TO_COOKIE = "sse_return_to"

JPEREZ = CasIdentity(user_id="5f1a2b3c", cas_user="jperez", names="Juan", last_names="Perez")


@pytest.fixture
def tickets() -> dict[str, CasIdentity | Exception]:
    """Lo que CAS responde a cada ticket; cada test agrega los suyos."""
    return {}


class FakeCas:
    """Como FakeTicketValidator, pero sobre el dict del test y no una copia.

    Asi un test puede agregar tickets despues de armar el cliente. Cada
    ticket sirve una vez, como en CAS.
    """

    def __init__(self, tickets: dict[str, CasIdentity | Exception]) -> None:
        self._tickets = tickets

    async def validate(self, ticket: str) -> CasIdentity | None:
        outcome = self._tickets.pop(ticket, None)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture
def secure() -> bool:
    return True


@pytest.fixture
def slo_enabled() -> bool:
    return True


@pytest.fixture
def client(
    db_session: Session, tickets: dict, secure: bool, slo_enabled: bool
) -> Iterator[TestClient]:
    settings: Settings = get_settings().model_copy(
        update={
            "cas_url": CAS_URL,
            "cas_service_url": SERVICE_URL,
            "session_cookie_secure": secure,
            "cas_slo_enabled": slo_enabled,
        }
    )
    validator = FakeCas(tickets)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_ticket_validator] = lambda: validator
    # Sin seguir redirecciones: el contrato es justamente la redireccion.
    yield TestClient(app, follow_redirects=False)
    for dependency in (get_db, get_settings, get_ticket_validator):
        app.dependency_overrides.pop(dependency, None)


def set_cookies(response: httpx.Response) -> dict[str, Morsel]:
    """Las cookies del Set-Cookie, con sus atributos."""
    cookies: dict[str, Morsel] = {}
    for header in response.headers.get_list("set-cookie"):
        parsed = SimpleCookie()
        parsed.load(header)
        cookies.update(parsed)
    return cookies


def cookie_header(**cookies: str) -> dict[str, str]:
    # Como header y no con el cookie jar: una cookie Secure no viajaria a
    # http://testserver, y asi cada request lleva exactamente lo que se pide.
    return {"Cookie": "; ".join(f"{name}={value}" for name, value in cookies.items())}


def sessions(db_session: Session) -> list[UserSession]:
    db_session.expire_all()
    return list(db_session.scalars(select(UserSession)))


def idle_timeout() -> timedelta:
    return timedelta(minutes=get_settings().session_idle_minutes)


def set_last_seen(db_session: Session, value: datetime) -> None:
    db_session.execute(update(UserSession).values(last_seen_at=value))
    db_session.commit()


def last_seen(db_session: Session) -> datetime:
    [row] = sessions(db_session)
    return row.last_seen_at


def make_idle(db_session: Session) -> None:
    """Deja la sesion con mas de SESSION_IDLE_MINUTES sin actividad."""
    set_last_seen(db_session, datetime.now(UTC) - idle_timeout() - timedelta(seconds=1))


SESSION_REQUIRED_BODY = {"detail": "Sesión inexistente o vencida", "code": "session_required"}
SESSION_IDLE_BODY = {"detail": "Sesión cerrada por inactividad", "code": "session_idle"}


# La cookie que deja GET /login (con la ruta `/`): /validate solo acepta el
# ticket de un login que empezo en este navegador.
LOGIN_STARTED = {RETURN_TO_COOKIE: quote("/", safe="")}


def validate(client: TestClient, ticket: str, **cookies: str) -> httpx.Response:
    """La vuelta de CAS a /validate en un navegador que paso por /login."""
    return client.get(
        VALIDATE, params={"ticket": ticket}, headers=cookie_header(**LOGIN_STARTED, **cookies)
    )


def login_with(client: TestClient, tickets: dict, ticket: str = "ST-1", **cookies: str) -> str:
    """Pasa por /validate con un ticket valido y devuelve la cookie de sesion."""
    tickets[ticket] = JPEREZ
    response = validate(client, ticket, **cookies)
    assert response.status_code == 302
    return set_cookies(response)[SESSION_COOKIE].value


# --- GET /login ----------------------------------------------------------------


def test_login_redirige_a_cas_con_la_service_url_exacta(client: TestClient):
    response = client.get(LOGIN, params={"to": "/realtime"})

    assert response.status_code == 302
    # CAS compara la service textualmente con la de la validacion.
    assert response.headers["location"] == (
        f"{CAS_URL}/login?service={quote(VALIDATE_URL, safe='')}"
    )


def test_login_guarda_la_ruta_de_vuelta_en_una_cookie(client: TestClient):
    response = client.get(LOGIN, params={"to": "/historicos?op=OP-1"})

    cookie = set_cookies(response)[RETURN_TO_COOKIE]
    assert cookie.value == quote("/historicos?op=OP-1", safe="")
    assert cookie["path"] == "/api/v1/auth"
    assert cookie["max-age"] == "600"
    assert cookie["httponly"] is True
    assert cookie["samesite"].lower() == "lax"
    assert cookie["secure"] is True


@pytest.mark.parametrize("secure", [False])
def test_sin_https_las_cookies_no_son_secure(client: TestClient):
    response = client.get(LOGIN, params={"to": "/realtime"})

    assert not set_cookies(response)[RETURN_TO_COOKIE]["secure"]


@pytest.mark.parametrize(
    "to",
    [
        "//sitio.com",
        "https://sitio.com",
        "/\\sitio.com",
        "realtime",
        "",
        "/api/v1/auth/me",
        "/api",
        "/x/../api/v1/auth/me",
        "/x/%2e%2e/api/v1/auth/me",
        "/realtime\r\nSet-Cookie: x=1",
    ],
)
def test_una_ruta_de_vuelta_ajena_se_reemplaza_por_la_raiz(client: TestClient, to: str):
    response = client.get(LOGIN, params={"to": to})

    assert set_cookies(response)[RETURN_TO_COOKIE].value == quote("/", safe="")


def test_sin_to_se_vuelve_a_la_raiz(client: TestClient):
    response = client.get(LOGIN)

    assert set_cookies(response)[RETURN_TO_COOKIE].value == quote("/", safe="")


def test_con_sesion_valida_login_va_directo_a_la_ruta(client: TestClient, tickets: dict):
    raw = login_with(client, tickets)

    response = client.get(
        LOGIN, params={"to": "/realtime"}, headers=cookie_header(**{SESSION_COOKIE: raw})
    )

    assert response.status_code == 302
    assert response.headers["location"] == "/realtime"
    assert RETURN_TO_COOKIE not in set_cookies(response)


def test_con_una_sesion_invalida_login_pasa_por_cas(client: TestClient):
    response = client.get(
        LOGIN, params={"to": "/realtime"}, headers=cookie_header(**{SESSION_COOKIE: "vieja"})
    )

    assert response.headers["location"].startswith(f"{CAS_URL}/login?")


def test_con_una_sesion_inactiva_login_pasa_por_el_logout_por_inactividad(
    client: TestClient, tickets: dict, db_session: Session
):
    """La sesion de CAS sigue abierta: ir directo a CAS entraria sin pedir la
    contrasena (ADR 0007, D2). Pasa por el logout, que la cierra."""
    raw = login_with(client, tickets)
    make_idle(db_session)

    response = client.get(
        LOGIN, params={"to": "/realtime"}, headers=cookie_header(**{SESSION_COOKIE: raw})
    )

    assert response.status_code == 302
    assert response.headers["location"] == "/api/v1/auth/logout?reason=idle"
    assert sessions(db_session) == []


# --- GET /validate -------------------------------------------------------------


def test_validate_abre_la_sesion_y_vuelve_a_la_ruta_pedida(
    client: TestClient, tickets: dict, db_session: Session
):
    tickets["ST-1"] = JPEREZ

    response = client.get(
        VALIDATE,
        params={"ticket": "ST-1"},
        headers=cookie_header(**{RETURN_TO_COOKIE: quote("/realtime?x=1", safe="")}),
    )

    assert response.status_code == 302
    assert response.headers["location"] == "/realtime?x=1"
    cookies = set_cookies(response)
    session = cookies[SESSION_COOKIE]
    assert session["path"] == "/"
    assert session["httponly"] is True
    assert session["samesite"].lower() == "lax"
    assert session["secure"] is True
    # Cookie de sesion del navegador: el vencimiento lo decide el servidor.
    assert session["max-age"] == ""
    assert session["expires"] == ""
    [row] = sessions(db_session)
    assert row.id == hash_secret(session.value)
    assert row.user_id == "5f1a2b3c"
    assert row.ip_address == "testclient"


def test_validate_borra_la_cookie_de_la_ruta_de_vuelta(client: TestClient, tickets: dict):
    tickets["ST-1"] = JPEREZ

    response = client.get(
        VALIDATE,
        params={"ticket": "ST-1"},
        headers=cookie_header(**{RETURN_TO_COOKIE: quote("/realtime", safe="")}),
    )

    cookie = set_cookies(response)[RETURN_TO_COOKIE]
    assert cookie.value == ""
    assert cookie["max-age"] == "0"
    # Se borra con el mismo path con el que se creo; si no, el navegador la
    # considera otra cookie y la original sigue ahi.
    assert cookie["path"] == "/api/v1/auth"


@pytest.mark.parametrize("secure", [False])
def test_validate_sin_https_la_cookie_de_sesion_no_es_secure(client: TestClient, tickets: dict):
    tickets["ST-1"] = JPEREZ

    response = validate(client, "ST-1")

    assert not set_cookies(response)[SESSION_COOKIE]["secure"]


def test_la_ruta_de_vuelta_sobrevive_el_viaje_por_cas(client: TestClient, tickets: dict):
    """De /login a /validate pasando por la cookie, con caracteres que no
    van sueltos en una cookie (`;`, `,`, espacio, `%`) y no ASCII."""
    to = "/historicos?q=a;b,c d&p=100%25&op=Operación"
    login = client.get(LOGIN, params={"to": to})
    stored = set_cookies(login)[RETURN_TO_COOKIE].value
    tickets["ST-1"] = JPEREZ

    response = client.get(
        VALIDATE, params={"ticket": "ST-1"}, headers=cookie_header(**{RETURN_TO_COOKIE: stored})
    )

    assert httpx.URL(response.headers["location"]) == httpx.URL(to)


def test_validate_con_la_ruta_raiz_va_a_la_raiz(client: TestClient, tickets: dict):
    tickets["ST-1"] = JPEREZ

    response = validate(client, "ST-1")

    assert response.headers["location"] == "/"


@pytest.mark.parametrize("cookies", [{}, {RETURN_TO_COOKIE: ""}])
def test_validate_sin_login_iniciado_en_el_navegador_no_usa_el_ticket(
    client: TestClient, tickets: dict, db_session: Session, cookies: dict
):
    # CSRF de login: un link a /validate con el ticket de otra persona
    # dejaba a quien lo abria adentro con la cuenta ajena, y le cerraba la
    # suya. Sin la cookie de /login, el ticket ni se consulta a CAS.
    tickets["ST-ajeno"] = JPEREZ
    previous = login_with(client, tickets, "ST-1")

    response = client.get(
        VALIDATE,
        params={"ticket": "ST-ajeno"},
        headers=cookie_header(**cookies, **{SESSION_COOKIE: previous}),
    )

    assert response.status_code == 302
    assert response.headers["location"] == "/login?error=cas_rejected"
    assert SESSION_COOKIE not in set_cookies(response)
    # La sesion del navegador sigue, el ticket no se uso y no se audito.
    assert [row.id for row in sessions(db_session)] == [hash_secret(previous)]
    assert "ST-ajeno" in tickets
    assert [entry[2:4] for entry in audit_entries(db_session)] == [("login", "success")]


def test_validate_vuelve_a_sanear_la_ruta_de_la_cookie(client: TestClient, tickets: dict):
    tickets["ST-1"] = JPEREZ

    response = client.get(
        VALIDATE,
        params={"ticket": "ST-1"},
        headers=cookie_header(**{RETURN_TO_COOKIE: quote("//sitio.com", safe="")}),
    )

    assert response.headers["location"] == "/"


def test_validate_reemplaza_la_sesion_anterior_del_navegador(
    client: TestClient, tickets: dict, db_session: Session
):
    previous = login_with(client, tickets, "ST-1")

    current = login_with(client, tickets, "ST-2", **{SESSION_COOKIE: previous})

    assert [row.id for row in sessions(db_session)] == [hash_secret(current)]


def test_ticket_rechazado_vuelve_al_login_con_error(
    client: TestClient, db_session: Session
):
    response = validate(client, "ST-desconocido")

    assert response.status_code == 302
    assert response.headers["location"] == "/login?error=cas_rejected"
    assert SESSION_COOKIE not in set_cookies(response)
    assert sessions(db_session) == []


def test_ticket_reutilizado_vuelve_al_login_con_error(client: TestClient, tickets: dict):
    login_with(client, tickets, "ST-1")

    response = validate(client, "ST-1")

    assert response.headers["location"] == "/login?error=cas_rejected"


def test_cas_caido_vuelve_al_login_con_error(
    client: TestClient, tickets: dict, db_session: Session
):
    tickets["ST-1"] = CasUnavailableError("timeout")

    response = validate(client, "ST-1")

    assert response.status_code == 302
    assert response.headers["location"] == "/login?error=cas_unavailable"
    assert SESSION_COOKIE not in set_cookies(response)
    assert sessions(db_session) == []


@pytest.mark.parametrize("params", [{}, {"ticket": ""}])
def test_sin_ticket_vuelve_al_login(client: TestClient, params: dict):
    response = client.get(VALIDATE, params=params)

    assert response.status_code == 302
    assert response.headers["location"] == "/login"


# --- GET /me -------------------------------------------------------------------


def test_me_con_la_sesion_recien_abierta(client: TestClient, tickets: dict):
    raw = login_with(client, tickets)

    response = client.get(ME, headers=cookie_header(**{SESSION_COOKIE: raw}))

    assert response.status_code == 200
    assert response.json() == {
        "id": "5f1a2b3c",
        "names": "Juan",
        "last_names": "Perez",
        "full_name": "Juan Perez",
        "idle_timeout_seconds": get_settings().session_idle_minutes * 60,
    }


def test_me_sin_sesion_devuelve_418(client: TestClient):
    response = client.get(ME)

    assert response.status_code == 418
    assert response.json() == SESSION_REQUIRED_BODY


def test_me_con_la_sesion_vencida_devuelve_418(
    client: TestClient, tickets: dict, db_session: Session
):
    raw = login_with(client, tickets)
    db_session.execute(
        update(UserSession).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )

    response = client.get(ME, headers=cookie_header(**{SESSION_COOKIE: raw}))

    assert response.status_code == 418
    # El vencimiento comun, no un cierre por inactividad.
    assert response.json() == SESSION_REQUIRED_BODY
    assert sessions(db_session) == []


def test_me_con_la_sesion_inactiva_devuelve_418_session_idle(
    client: TestClient, tickets: dict, db_session: Session
):
    raw = login_with(client, tickets)
    make_idle(db_session)

    response = client.get(ME, headers=cookie_header(**{SESSION_COOKIE: raw}))

    assert response.status_code == 418
    assert response.json() == SESSION_IDLE_BODY
    assert sessions(db_session) == []
    # Ya borrada, la misma cookie es una sesion inexistente.
    again = client.get(ME, headers=cookie_header(**{SESSION_COOKIE: raw}))
    assert again.json() == SESSION_REQUIRED_BODY


def test_una_request_no_extiende_la_sesion(
    client: TestClient, tickets: dict, db_session: Session
):
    """ADR 0007: el SPA hace requests solo, sin nadie delante."""
    raw = login_with(client, tickets)
    before = datetime.now(UTC) - timedelta(minutes=1)
    set_last_seen(db_session, before)

    assert client.get(ME, headers=cookie_header(**{SESSION_COOKIE: raw})).status_code == 200

    # Con un UPDATE de last_seen_at, la request habria corrido la inactividad.
    assert last_seen(db_session) == before


# --- POST /activity -------------------------------------------------------------


def post_activity(client: TestClient, raw: str | None) -> httpx.Response:
    cookies = cookie_header(**{SESSION_COOKIE: raw}) if raw else {}
    return client.post(ACTIVITY, headers={**AJAX_HEADERS, **cookies})


def test_la_actividad_extiende_la_sesion(
    client: TestClient, tickets: dict, db_session: Session
):
    raw = login_with(client, tickets)
    before = datetime.now(UTC) - timedelta(minutes=1)
    set_last_seen(db_session, before)

    response = post_activity(client, raw)

    assert response.status_code == 204
    assert response.content == b""
    assert last_seen(db_session) > before + timedelta(seconds=59)


def test_un_aviso_a_menos_de_30_s_del_anterior_se_ignora_sin_error(
    client: TestClient, tickets: dict, db_session: Session
):
    raw = login_with(client, tickets)
    before = datetime.now(UTC) - timedelta(seconds=25)
    set_last_seen(db_session, before)

    response = post_activity(client, raw)

    assert response.status_code == 204
    assert last_seen(db_session) == before


def test_un_aviso_a_30_s_o_mas_del_anterior_se_guarda(
    client: TestClient, tickets: dict, db_session: Session
):
    raw = login_with(client, tickets)
    before = datetime.now(UTC) - timedelta(seconds=30)
    set_last_seen(db_session, before)

    assert post_activity(client, raw).status_code == 204

    assert last_seen(db_session) > before


def test_la_actividad_sin_sesion_devuelve_418(client: TestClient):
    response = post_activity(client, None)

    assert response.status_code == 418
    assert response.json() == SESSION_REQUIRED_BODY


def test_la_actividad_con_la_sesion_inactiva_no_la_revive(
    client: TestClient, tickets: dict, db_session: Session
):
    """Un "Seguir conectado" que llega tarde: la sesion ya vencio."""
    raw = login_with(client, tickets)
    make_idle(db_session)

    response = post_activity(client, raw)

    assert response.status_code == 418
    assert response.json() == SESSION_IDLE_BODY
    assert sessions(db_session) == []


def test_la_actividad_exige_el_header_x_client_ajax(client: TestClient, tickets: dict):
    raw = login_with(client, tickets)

    response = client.post(ACTIVITY, headers=cookie_header(**{SESSION_COOKIE: raw}))

    assert response.status_code == 403


# --- GET /logout ---------------------------------------------------------------


def test_logout_borra_la_sesion(client: TestClient, tickets: dict, db_session: Session):
    raw = login_with(client, tickets)

    client.get(LOGOUT, headers=cookie_header(**{SESSION_COOKIE: raw}))

    assert sessions(db_session) == []
    # La cookie deja de servir aunque el navegador la siguiera mandando.
    assert client.get(ME, headers=cookie_header(**{SESSION_COOKIE: raw})).status_code == 418


def test_logout_redirige_al_logout_de_cas(client: TestClient, tickets: dict):
    raw = login_with(client, tickets)

    response = client.get(LOGOUT, headers=cookie_header(**{SESSION_COOKIE: raw}))

    assert response.status_code == 302
    # Sin pasar por CAS, el proximo login entraria sin pedir la contrasena.
    # CAS vuelve despues a la pantalla de login del SPA.
    assert response.headers["location"] == (
        f"{CAS_URL}/logout?service={quote(f'{SERVICE_URL}/login', safe='')}"
    )


def test_logout_por_inactividad_vuelve_al_login_con_el_motivo(client: TestClient, tickets: dict):
    raw = login_with(client, tickets)

    response = client.get(
        LOGOUT, params={"reason": "idle"}, headers=cookie_header(**{SESSION_COOKIE: raw})
    )

    assert response.status_code == 302
    assert response.headers["location"] == (
        f"{CAS_URL}/logout?service={quote(f'{SERVICE_URL}/login?reason=idle', safe='')}"
    )


@pytest.mark.parametrize("reason", ["otro", "", "IDLE"])
def test_logout_con_otro_motivo_es_el_logout_comun(
    client: TestClient, tickets: dict, db_session: Session, reason: str
):
    raw = login_with(client, tickets)

    response = client.get(
        LOGOUT, params={"reason": reason}, headers=cookie_header(**{SESSION_COOKIE: raw})
    )

    assert response.status_code == 302
    assert response.headers["location"] == (
        f"{CAS_URL}/logout?service={quote(f'{SERVICE_URL}/login', safe='')}"
    )
    assert audit_entries(db_session)[1:] == [("5f1a2b3c", IP, "logout", "success", None)]


def test_logout_borra_la_cookie_con_sus_atributos(client: TestClient, tickets: dict):
    raw = login_with(client, tickets)

    response = client.get(LOGOUT, headers=cookie_header(**{SESSION_COOKIE: raw}))

    cookie = set_cookies(response)[SESSION_COOKIE]
    assert cookie.value == ""
    assert cookie["max-age"] == "0"
    # Con el mismo path con el que se creo: si no, el navegador la considera
    # otra cookie y la original sigue ahi.
    assert cookie["path"] == "/"
    assert cookie["httponly"] is True
    assert cookie["secure"] is True


def test_logout_es_idempotente(client: TestClient, tickets: dict, db_session: Session):
    raw = login_with(client, tickets)
    client.get(LOGOUT, headers=cookie_header(**{SESSION_COOKIE: raw}))

    again = client.get(LOGOUT, headers=cookie_header(**{SESSION_COOKIE: raw}))

    assert again.status_code == 302
    assert again.headers["location"].startswith(f"{CAS_URL}/logout?")
    assert sessions(db_session) == []


def test_logout_sin_cookie_igual_pasa_por_cas(client: TestClient):
    """No exige sesion: alguien con la del SSE vencida puede tener abierta
    todavia la de CAS, y el boton de salir tiene que cerrarla."""
    response = client.get(LOGOUT)

    assert response.status_code == 302
    assert response.headers["location"].startswith(f"{CAS_URL}/logout?")


def test_logout_no_cierra_las_sesiones_de_otros(
    client: TestClient, tickets: dict, db_session: Session
):
    mia = login_with(client, tickets, "ST-1")
    otra = login_with(client, tickets, "ST-2")

    client.get(LOGOUT, headers=cookie_header(**{SESSION_COOKIE: mia}))

    assert [row.id for row in sessions(db_session)] == [hash_secret(otra)]


@pytest.mark.parametrize("site", ["cross-site", "same-site"])
def test_un_logout_que_viene_de_otro_sitio_no_cierra_la_sesion(
    client: TestClient, tickets: dict, db_session: Session, site: str
):
    # CSRF de logout: un link o una redireccion desde otra pagina (incluida
    # la de otro sistema de la UNC) cerraba la sesion y la de CAS.
    raw = login_with(client, tickets)

    response = client.get(
        LOGOUT, headers={**cookie_header(**{SESSION_COOKIE: raw}), "Sec-Fetch-Site": site}
    )

    assert response.status_code == 302
    assert response.headers["location"] == "/"
    assert SESSION_COOKIE not in set_cookies(response)
    assert len(sessions(db_session)) == 1
    assert [entry[2] for entry in audit_entries(db_session)] == ["login"]


@pytest.mark.parametrize("site", ["same-origin", "none", None])
def test_un_logout_del_propio_sse_o_tipeado_cierra_la_sesion(
    client: TestClient, tickets: dict, db_session: Session, site: str | None
):
    # `same-origin`: el boton del SPA. `none`: la URL tipeada. Sin el header:
    # curl o un navegador que no lo manda.
    raw = login_with(client, tickets)
    headers = cookie_header(**{SESSION_COOKIE: raw})
    if site is not None:
        headers["Sec-Fetch-Site"] = site

    response = client.get(LOGOUT, headers=headers)

    assert response.headers["location"].startswith(f"{CAS_URL}/logout")
    assert sessions(db_session) == []


# --- POST /validate (Single Logout) ---------------------------------------------


def single_logout_form(ticket: str) -> dict[str, str]:
    """El formulario que manda CAS para cerrar la sesion abierta con `ticket`."""
    session_index = f"<samlp:SessionIndex>{ticket}</samlp:SessionIndex>"
    return {"logoutRequest": logout_request(session_index)}


def single_logout(client: TestClient, ticket: str) -> httpx.Response:
    # Como lo manda CAS: formulario, sin cookie ni X-Client-Ajax.
    return client.post(VALIDATE, data=single_logout_form(ticket))


def test_single_logout_borra_la_sesion_del_ticket_y_responde_200(
    client: TestClient, tickets: dict, db_session: Session
):
    raw = login_with(client, tickets, "ST-1")
    otra = login_with(client, tickets, "ST-2")

    response = single_logout(client, "ST-1")

    assert response.status_code == 200
    assert [row.id for row in sessions(db_session)] == [hash_secret(otra)]
    assert client.get(ME, headers=cookie_header(**{SESSION_COOKIE: raw})).status_code == 418


def test_single_logout_de_un_ticket_desconocido_responde_202(
    client: TestClient, tickets: dict, db_session: Session
):
    login_with(client, tickets, "ST-1")

    response = single_logout(client, "ST-de-otro-sistema")

    assert response.status_code == 202
    assert len(sessions(db_session)) == 1


def test_single_logout_repetido_responde_202(client: TestClient, tickets: dict):
    login_with(client, tickets, "ST-1")
    single_logout(client, "ST-1")

    assert single_logout(client, "ST-1").status_code == 202


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"logoutRequest": ""},
        {"logoutRequest": "esto no es XML"},
        {"logoutRequest": "<otra-cosa/>"},
        {"otroCampo": "x"},
    ],
    ids=["vacio", "campo-vacio", "no-xml", "otro-xml", "otro-campo"],
)
def test_un_aviso_que_no_se_entiende_responde_202(
    client: TestClient, tickets: dict, db_session: Session, body: dict
):
    login_with(client, tickets, "ST-1")

    response = client.post(VALIDATE, data=body)

    assert response.status_code == 202
    assert len(sessions(db_session)) == 1


def test_un_cuerpo_que_no_es_utf8_responde_202(client: TestClient):
    response = client.post(
        VALIDATE,
        content=b"logoutRequest=\xff\xfe",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )

    assert response.status_code == 202


def test_un_cuerpo_con_demasiados_campos_responde_202(client: TestClient):
    response = client.post(VALIDATE, data={f"campo{i}": "x" for i in range(100)})

    assert response.status_code == 202


def test_un_cuerpo_demasiado_grande_responde_413_sin_leerlo_entero(
    client: TestClient, tickets: dict, db_session: Session
):
    # El endpoint es publico: sin tope, el cuerpo entero se cargaba en
    # memoria antes de mirarlo.
    login_with(client, tickets, "ST-1")
    form = single_logout_form("ST-1")
    form["relleno"] = "x" * (LOGOUT_REQUEST_MAX_BYTES + 1)

    response = client.post(VALIDATE, data=form)

    assert response.status_code == 413
    assert len(sessions(db_session)) == 1


def test_un_cuerpo_grande_sin_content_length_tambien_se_corta(client: TestClient):
    # En chunks, sin Content-Length: el tope se controla mientras se lee.
    def body():
        for _ in range(LOGOUT_REQUEST_MAX_BYTES // 1024 + 10):
            yield b"x" * 1024

    response = client.post(VALIDATE, content=body())

    assert response.status_code == 413


@pytest.mark.parametrize("slo_enabled", [False])
def test_con_el_single_logout_deshabilitado_responde_202_sin_borrar(
    client: TestClient, tickets: dict, db_session: Session
):
    login_with(client, tickets, "ST-1")

    response = single_logout(client, "ST-1")

    assert response.status_code == 202
    assert len(sessions(db_session)) == 1


# --- Contrato ------------------------------------------------------------------


@pytest.mark.parametrize("path", [LOGIN, VALIDATE, LOGOUT])
def test_el_openapi_documenta_la_redireccion_que_responden(client: TestClient, path: str):
    responses = client.get("/openapi.json").json()["paths"][path]["get"]["responses"]

    assert "302" in responses
    assert "307" not in responses


def test_el_openapi_documenta_las_respuestas_del_single_logout(client: TestClient):
    responses = client.get("/openapi.json").json()["paths"][VALIDATE]["post"]["responses"]

    assert {"200", "202"} <= set(responses)


# --- Auditoria (CU01: "el acceso queda registrado en los logs") ----------------


def audit_entries(db_session: Session) -> list[tuple]:
    """(user, ip, action, result, detail) de cada entrada, en orden."""
    db_session.expire_all()
    return [
        (row.user, row.ip_address, row.action, row.result, row.detail)
        for row in db_session.scalars(select(AuditLog).order_by(AuditLog.id))
    ]


# TestClient se presenta con esta IP (request.client.host).
IP = "testclient"


def test_un_login_exitoso_queda_auditado(
    client: TestClient, tickets: dict, db_session: Session
):
    login_with(client, tickets)

    assert audit_entries(db_session) == [("5f1a2b3c", IP, "login", "success", None)]
    [entry] = db_session.scalars(select(AuditLog))
    assert entry.created_at is not None


def test_un_ticket_rechazado_queda_auditado(client: TestClient, db_session: Session):
    validate(client, "ST-desconocido")

    assert audit_entries(db_session) == [(None, IP, "login", "failure", "invalid_ticket")]


def test_cas_caido_queda_auditado(client: TestClient, tickets: dict, db_session: Session):
    tickets["ST-1"] = CasUnavailableError("timeout")

    validate(client, "ST-1")

    assert audit_entries(db_session) == [(None, IP, "login", "failure", "cas_unavailable")]


@pytest.mark.parametrize("params", [{}, {"ticket": ""}])
def test_validate_sin_ticket_no_se_audita(
    client: TestClient, db_session: Session, params: dict
):
    """Sin ticket no hubo intento de login: no hay nada que registrar."""
    client.get(VALIDATE, params=params)

    assert audit_entries(db_session) == []


def test_un_logout_queda_auditado(client: TestClient, tickets: dict, db_session: Session):
    raw = login_with(client, tickets)

    client.get(LOGOUT, headers=cookie_header(**{SESSION_COOKIE: raw}))

    assert audit_entries(db_session)[1:] == [("5f1a2b3c", IP, "logout", "success", None)]


def test_un_logout_sin_sesion_queda_auditado_sin_usuario(
    client: TestClient, db_session: Session
):
    client.get(LOGOUT)

    assert audit_entries(db_session) == [(None, IP, "logout", "success", None)]


def test_un_logout_por_inactividad_queda_auditado_con_el_motivo(
    client: TestClient, tickets: dict, db_session: Session
):
    raw = login_with(client, tickets)

    client.get(LOGOUT, params={"reason": "idle"}, headers=cookie_header(**{SESSION_COOKIE: raw}))

    assert audit_entries(db_session)[1:] == [("5f1a2b3c", IP, "logout", "success", "idle")]


def test_la_inactividad_que_detecta_el_servidor_queda_auditada(
    client: TestClient, tickets: dict, db_session: Session
):
    """El servidor la da por inactiva y el navegador hace despues el logout:
    la fila con el usuario la escribe el servidor, y el logout ya no
    encuentra la sesion (ADR 0007)."""
    raw = login_with(client, tickets)
    make_idle(db_session)

    client.get(ME, headers=cookie_header(**{SESSION_COOKIE: raw}))
    client.get(LOGOUT, params={"reason": "idle"}, headers=cookie_header(**{SESSION_COOKIE: raw}))

    assert audit_entries(db_session)[1:] == [
        ("5f1a2b3c", IP, "logout", "success", "idle"),
        (None, IP, "logout", "success", "idle"),
    ]


def test_un_single_logout_queda_auditado(
    client: TestClient, tickets: dict, db_session: Session
):
    login_with(client, tickets, "ST-1")

    single_logout(client, "ST-1")

    assert audit_entries(db_session)[1:] == [("5f1a2b3c", IP, "slo", "success", None)]


def test_un_single_logout_que_no_cierra_nada_no_se_audita(
    client: TestClient, db_session: Session
):
    single_logout(client, "ST-de-otro-sistema")

    assert audit_entries(db_session) == []


def test_si_falla_la_auditoria_igual_se_entra_y_se_sale(
    client: TestClient, tickets: dict, db_session: Session, monkeypatch
):
    def falla(*args, **kwargs):
        raise OperationalError("INSERT INTO audit_logs", {}, Exception("base caida"))

    monkeypatch.setattr(AuditRepository, "add", falla)

    raw = login_with(client, tickets)
    me = client.get(ME, headers=cookie_header(**{SESSION_COOKIE: raw}))
    assert me.status_code == 200

    logout = client.get(LOGOUT, headers=cookie_header(**{SESSION_COOKIE: raw}))
    assert logout.headers["location"].startswith(f"{CAS_URL}/logout?")
    assert sessions(db_session) == []
