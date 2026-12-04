# Sesion de prueba para los tests de los routers de dominio.
#
# Esos tests prueban su dominio, no el login: les alcanza con una cookie que
# get_current_user() acepte, y asi no necesitan la base. El servicio de
# sesiones real (vencimientos, inactividad) se prueba contra Postgres en
# tests/domains/auth/.
#
# Uso: pedir el fixture `fake_sessions` (tests/conftest.py) y mandar
# `headers=session_headers()` en cada request, o `headers=websocket_headers()`
# al abrir un WebSocket.
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta

from app.config.settings import get_settings
from app.core.exceptions import SessionRequiredError
from app.domains.auth.schemas import AuthenticatedUser
from app.domains.auth.service import SessionDeadline

# La cookie lleva el usuario en claro, para que cada test elija quien es.
TEST_SESSION_PREFIX = "sesion-de-prueba:"

# El header anti-CSRF que el SPA manda en todos sus requests (ver app/main.py).
AJAX_HEADERS = {"X-Client-Ajax": "1"}


def session_headers(user_id: str = "jperez") -> dict[str, str]:
    """Headers de un request del SPA con una sesion valida para `user_id`.

    La cookie va como header y no con `cookies=`: httpx desaconseja las
    cookies por request, y asi cada request lleva exactamente la que se le
    pasa. Incluye X-Client-Ajax, como todo request del SPA.
    """
    cookie_name = get_settings().session_cookie_name
    return {**AJAX_HEADERS, "Cookie": f"{cookie_name}={TEST_SESSION_PREFIX}{user_id}"}


def websocket_headers(user_id: str = "jperez") -> dict[str, str]:
    """Headers del handshake WebSocket de un navegador en el SPA.

    El navegador manda la cookie y el Origin solo; el backend exige los dos
    (ver app/websocket/dependencies.py).
    """
    return {**session_headers(user_id), "Origin": get_settings().allowed_origin}


# Id de sesion (lo que en la base es el sha256 de la cookie) de cada usuario.
SESSION_ID_PREFIX = "hash-de-"


class StubAuthService:
    """Reemplazo de AuthService que acepta solo las cookies de session_headers()."""

    def resolve(self, raw: str, now: datetime, ip: str) -> AuthenticatedUser:
        if not raw.startswith(TEST_SESSION_PREFIX):
            raise SessionRequiredError("La sesion no existe")
        user_id = raw.removeprefix(TEST_SESSION_PREFIX)
        return AuthenticatedUser(
            session_id=f"{SESSION_ID_PREFIX}{user_id}",
            id=user_id,
            names=None,
            last_names=None,
            full_name=user_id,
        )

    def session_deadline(self, session_id: str, now: datetime, ip: str) -> SessionDeadline:
        if not session_id.startswith(SESSION_ID_PREFIX):
            raise SessionRequiredError("La sesion no existe")
        # Mas de lo que dura cualquier test: el vigilante no llega a cerrar.
        return SessionDeadline(at=now + timedelta(hours=1), idle=False)

    def record_activity(self, session_id: str, now: datetime) -> bool:
        return True


@contextmanager
def open_stub_service() -> Iterator[StubAuthService]:
    """Reemplazo de la fabrica de get_auth_service_factory(), la de los WebSocket."""
    yield StubAuthService()
