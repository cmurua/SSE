# Registro de los WebSocket abiertos de cada sesion de servidor, para poder
# cortarlos cuando la sesion se cierra: logout, Single Logout o un login
# nuevo en el mismo navegador (ver app/domains/auth/router.py).
#
# Sin esto, cerrar la sesion no alcanzaria: un WebSocket se autentica una sola
# vez, en el handshake, y seguiria recibiendo datos hasta que su vigilante
# notara la sesion borrada, que puede ser una hora despues.
#
# Vive en memoria del proceso. Vale porque el backend corre con un solo
# worker (ver docs/architecture/overview.md, "Riesgos"): con varios, el
# logout atendido por un worker no veria los sockets abiertos en otro.
#
# No sabe nada de autenticacion: solo asocia un id de sesion (el sha256 de la
# cookie) con sus conexiones. Lo llena get_current_user_ws()
# (app/websocket/dependencies.py).
import asyncio
import contextlib

from fastapi import WebSocket, WebSocketDisconnect

from app.websocket.events import WSCloseCode

SESSION_CLOSED_REASON = "Sesión cerrada"

_sockets: dict[str, set[WebSocket]] = {}


def register(session_id: str, websocket: WebSocket) -> None:
    _sockets.setdefault(session_id, set()).add(websocket)


def unregister(session_id: str, websocket: WebSocket) -> None:
    """Idempotente: la conexion pudo haberse sacado ya al cerrar la sesion."""
    sockets = _sockets.get(session_id)
    if sockets is None:
        return
    sockets.discard(websocket)
    if not sockets:
        del _sockets[session_id]


def open_count(session_id: str) -> int:
    return len(_sockets.get(session_id, ()))


async def close_policy_violation(websocket: WebSocket, reason: str) -> None:
    """Cierra con 1008 (volver al login), sin fallar si ya estaba cerrada.

    Son dos casos: el servidor ya mando su cierre (RuntimeError de Starlette)
    o el cliente se fue sin que el endpoint se enterara todavia, p. ej. uno
    que solo publica y no lee (WebSocketDisconnect). Sin suprimir el segundo,
    la tarea que cierra muere con una excepcion que nadie recoge y asyncio la
    reporta en el log.
    """
    with contextlib.suppress(RuntimeError, WebSocketDisconnect):
        await websocket.close(code=WSCloseCode.POLICY_VIOLATION, reason=reason)


async def close_session_sockets(session_id: str) -> None:
    """Cierra con 1008 todas las conexiones de la sesion.

    Las conexiones salen del registro en el acto. Cada endpoint termina por
    su cuenta cuando le llega el cierre, y su unregister() ya no encuentra
    nada que sacar.
    """
    sockets = _sockets.pop(session_id, set())
    await asyncio.gather(
        *(close_policy_violation(websocket, SESSION_CLOSED_REASON) for websocket in sockets)
    )
