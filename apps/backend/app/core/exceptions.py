# Excepciones de dominio y sus handlers HTTP. Los dominios lanzan estas
# excepciones; este modulo centraliza como se traducen a respuestas HTTP.
from fastapi import Request, WebSocket, WebSocketException
from fastapi.responses import JSONResponse
from starlette.websockets import WebSocketState


class DomainError(Exception):
    pass


class ReactorNotOperatingError(DomainError):
    pass


class OperationNotFoundError(DomainError):
    """La operacion no existe o sigue abierta: para historicos es lo mismo."""


# --- CAS --------------------------------------------------------------------


class CasUnavailableError(DomainError):
    """No se obtuvo una respuesta valida de CAS al validar un ticket.

    Timeout, error de red, status distinto de 200, XML malformado o una
    respuesta exitosa sin la identidad del usuario. Es distinto de un ticket
    rechazado (el validador devuelve None): aca el usuario no hizo nada mal
    y el mensaje que ve tiene que decir que CAS no esta disponible.
    """


# --- Sesion -----------------------------------------------------------------


# Convencion de `connect-cas2`, la libreria de los templates de la UNC: un
# request AJAX sin sesion recibe 418, y el SPA lo trata como "Se cerro la
# sesion". Un 401 no sirve para eso: no hay credenciales que el navegador
# pueda volver a mandar, hay que pasar de nuevo por CAS.
SESSION_REQUIRED_STATUS = 418


class SessionRequiredError(DomainError):
    """No hay una sesion valida: no existe, vencio o fue revocada.

    Tambien la lanza el login cuando CAS rechaza el ticket: en los dos casos
    el resultado es el mismo, el usuario tiene que (volver a) pasar por CAS.

    En REST es un 418 con `detail` (texto para humanos) y `code` (lo que lee
    el SPA); ver session_required_handler().
    """

    code = "session_required"
    detail = "Sesión inexistente o vencida"


class SessionIdleError(SessionRequiredError):
    """La sesion vencio por inactividad (ADR 0007).

    El SPA la trata distinto que al resto: hace el cierre por inactividad
    (logout con `reason=idle`, que cierra tambien la sesion de CAS) en vez de
    volver al login. Por eso viaja con su propio `code`, en el 418 y como
    motivo del cierre 1008 de los WebSocket.
    """

    code = "session_idle"
    detail = "Sesión cerrada por inactividad"


SESSION_REQUIRED_DETAIL = SessionRequiredError.detail
SESSION_IDLE_CODE = SessionIdleError.code


async def session_required_handler(request: Request, exc: SessionRequiredError) -> JSONResponse:
    """418 con `{"detail", "code"}`.

    Un handler y no HTTPException: esa solo admite `{"detail": ...}`, y el
    SPA decide por `code` (no por `detail`, que puede cambiar de redaccion).
    """
    return JSONResponse(
        status_code=SESSION_REQUIRED_STATUS,
        content={"detail": exc.detail, "code": exc.code},
    )


# --- WebSocket --------------------------------------------------------------


async def websocket_exception_handler(websocket: WebSocket, exc: WebSocketException) -> None:
    """Cierra la conexion de forma que el cliente RECIBA el codigo.

    El handler por defecto de Starlette llama a close() directamente. Si la
    conexion todavia no se acepto -- el caso de una dependency que rechaza el
    handshake, como get_current_user_ws() -- el servidor responde HTTP 403 y el
    codigo se pierde: el navegador solo ve un 1006 y no puede distinguir
    "sesion vencida" de "servidor caido".

    Por eso se acepta y se cierra en el acto. El cliente no llega a recibir
    ningun dato -- el endpoint nunca corrio y no hay suscripcion -- pero si el
    frame de cierre con su codigo y motivo.

    Ojo al testear: el TestClient de Starlette informa el codigo aun sin el
    accept, asi que un test que solo mire el codigo no detecta este problema.
    Ver tests/websocket/test_dependencies.py.
    """
    if websocket.application_state == WebSocketState.CONNECTING:
        await websocket.accept()
    await websocket.close(code=exc.code, reason=exc.reason)
