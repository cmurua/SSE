# Autenticacion de conexiones WebSocket: la misma sesion de servidor que REST
# (app/domains/auth/dependencies.py), validada ANTES de aceptar la conexion.
# El navegador manda la cookie de sesion sola en el handshake. El contrato
# -- que se exige y con que codigo se cierra -- esta en
# docs/architecture/websocket-protocol.md.
#
# Uso en un endpoint:
#
#     @router.websocket("/ws")
#     async def algo_ws(websocket: WebSocket, user: CurrentUserWS):
#         await manager.serve(WSTopic.ALGO, websocket)
#
# Si no hay sesion, el endpoint nunca se ejecuta: la dependency lanza
# WebSocketException y el handler de core/exceptions.py cierra la conexion
# con 1008, sin que el cliente llegue a suscribirse.
import asyncio
import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Annotated

import anyio
from fastapi import Depends, WebSocket, WebSocketException
from sqlalchemy.exc import SQLAlchemyError

from app.core.exceptions import SessionRequiredError
from app.domains.auth.dependencies import (
    SESSION_REQUIRED_DETAIL,
    AuthServiceFactory,
    AuthServiceFactoryDep,
    SettingsDep,
)
from app.domains.auth.schemas import AuthenticatedUser
from app.websocket import sessions
from app.websocket.events import WSCloseCode

logger = logging.getLogger(__name__)

ORIGIN_NOT_ALLOWED_REASON = "Origen no permitido"

# Minimo entre dos consultas del vigilante. Justo en el limite de
# inactividad la sesion todavia vale (ver AuthService.resolve), asi que al
# despertar en el vencimiento exacto la consulta puede devolver ese mismo
# instante: sin este piso, el vigilante consultaria la base en un loop.
MIN_RECHECK_SECONDS = 1.0
# Si la base no responde, el vigilante reintenta despues de esto. Mientras
# tanto la conexion sigue abierta: REST tampoco puede validar sesiones, y
# cortar todos los WebSocket por una caida de la base no protege nada.
DB_RETRY_SECONDS = 30.0


def _reject(reason: str) -> WebSocketException:
    return WebSocketException(code=WSCloseCode.POLICY_VIOLATION, reason=reason)


async def _watch_session(
    websocket: WebSocket,
    session_id: str,
    expires_at: datetime,
    open_service: AuthServiceFactory,
) -> None:
    """Cierra con 1008 cuando la sesion vence o desaparece.

    REST revalida la sesion en cada request; un WebSocket vive horas con un
    solo handshake. Duerme hasta el proximo vencimiento posible y recien ahi
    vuelve a consultar, porque la actividad REST de la misma sesion pudo
    haberlo corrido. El logout y el Single Logout no lo esperan: cierran en
    el acto con sessions.close_session_sockets().

    `expires_at` es el vencimiento que se leyo en el handshake.
    """

    def deadline() -> datetime | None:
        with open_service() as service:
            return service.session_deadline(session_id, datetime.now(UTC))

    while True:
        remaining = (expires_at - datetime.now(UTC)).total_seconds()
        await asyncio.sleep(max(remaining, MIN_RECHECK_SECONDS))
        try:
            # El repositorio es sincronico: en un hilo, para no frenar el
            # event loop (y con el, el resto de los WebSockets).
            next_expiry = await anyio.to_thread.run_sync(deadline)
        except SQLAlchemyError:
            logger.warning(
                "No se pudo consultar la sesion de un WebSocket; se reintenta en %.0f s",
                DB_RETRY_SECONDS,
                exc_info=True,
            )
            expires_at = datetime.now(UTC) + timedelta(seconds=DB_RETRY_SECONDS)
            continue

        if next_expiry is None:
            await sessions.close_policy_violation(websocket, SESSION_REQUIRED_DETAIL)
            return
        expires_at = next_expiry


async def get_current_user_ws(
    websocket: WebSocket, settings: SettingsDep, open_service: AuthServiceFactoryDep
) -> AsyncIterator[AuthenticatedUser]:
    """Usuario de la sesion de la cookie, o conexion cerrada con 1008.

    Es una dependency con `yield` para que el vigilante y el registro de la
    conexion vivan exactamente lo que vive el endpoint.
    """
    # Cross-Site WebSocket Hijacking: el handshake no pasa por CORS y el
    # navegador manda la cookie aunque la pagina sea de otro sitio. El header
    # Origin lo pone el navegador y una pagina no lo puede falsificar. Un
    # cliente sin navegador si puede, pero ese necesita la cookie igual.
    if websocket.headers.get("origin") != settings.allowed_origin:
        raise _reject(ORIGIN_NOT_ALLOWED_REASON)

    raw = websocket.cookies.get(settings.session_cookie_name)
    if not raw:
        raise _reject(SESSION_REQUIRED_DETAIL)

    def resolve() -> tuple[AuthenticatedUser, datetime | None]:
        with open_service() as service:
            now = datetime.now(UTC)
            user = service.resolve(raw, now)
            return user, service.session_deadline(user.session_id, now)

    try:
        user, expires_at = await anyio.to_thread.run_sync(resolve)
    except SessionRequiredError:
        raise _reject(SESSION_REQUIRED_DETAIL) from None
    if expires_at is None:
        # Se cerro entre las dos consultas (un logout en otra pestana).
        raise _reject(SESSION_REQUIRED_DETAIL)

    # Carrera aceptada: un logout que llega mientras corre resolve() (unos
    # milisegundos) no encuentra esta conexion en el registro. La cierra
    # igual el vigilante al despertar, como tarde al vencer la inactividad.
    sessions.register(user.session_id, websocket)
    watchdog = asyncio.create_task(
        _watch_session(websocket, user.session_id, expires_at, open_service),
        name="ws-session-watchdog",
    )
    try:
        yield user
    finally:
        watchdog.cancel()
        sessions.unregister(user.session_id, websocket)


# Mismo criterio que CurrentUser en domains/auth/dependencies.py: proteger un
# WebSocket es una anotacion.
CurrentUserWS = Annotated[AuthenticatedUser, Depends(get_current_user_ws)]
