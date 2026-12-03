# Excepciones de dominio y sus handlers HTTP. Los dominios lanzan estas
# excepciones; este modulo centraliza como se traducen a respuestas HTTP.
from fastapi import WebSocket, WebSocketException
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


class SessionRequiredError(DomainError):
    """No hay una sesion valida: no existe, vencio o fue revocada.

    Tambien la lanza el login cuando CAS rechaza el ticket: en los dos casos
    el resultado es el mismo, el usuario tiene que (volver a) pasar por CAS.
    """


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
