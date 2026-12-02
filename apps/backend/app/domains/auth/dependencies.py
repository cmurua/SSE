# Composition root de autenticacion: arma el validador de CAS y el servicio de
# sesiones, y expone get_current_user() para proteger endpoints REST. La
# identidad la establece CAS de la UNC y se guarda en una sesion de servidor
# (ver docs/decisions/0003-autenticacion-con-cas.md).
#
# Es el unico lugar que sabe que validador concreto se usa: los tests lo
# reemplazan con `app.dependency_overrides[get_ticket_validator]`.
#
# El WebSocket todavia se autentica con el access token propio, hasta la
# tarea 1.9 (ver app/websocket/dependencies.py).
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import APIKeyCookie
from sqlalchemy.orm import Session

from app.config.settings import Settings, get_settings
from app.core.exceptions import SessionRequiredError
from app.db.session import get_db
from app.domains.auth.cas import CasTicketValidator, TicketValidator
from app.domains.auth.repository import SessionRepository
from app.domains.auth.schemas import AuthenticatedUser
from app.domains.auth.service import AuthService

# Convencion de `connect-cas2`, la libreria de los templates de la UNC: un
# request AJAX sin sesion recibe 418, y el SPA lo trata como "Se cerro la
# sesion". Un 401 no sirve para eso: no hay credenciales que el navegador
# pueda volver a mandar, hay que pasar de nuevo por CAS.
SESSION_REQUIRED_STATUS = 418
SESSION_REQUIRED_DETAIL = "Sesión inexistente o vencida"

# auto_error=False: sin cookie llega None y el 418 lo armamos nosotros (por
# defecto seria un 401). Se usa APIKeyCookie y no request.cookies para que
# /docs muestre los endpoints protegidos con su candado.
session_cookie = APIKeyCookie(
    name=get_settings().session_cookie_name,
    auto_error=False,
    description="Cookie de la sesion de servidor; se obtiene con GET /auth/login.",
)

SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_ticket_validator(settings: SettingsDep) -> TicketValidator:
    return CasTicketValidator(settings)


def get_auth_service(
    db: Annotated[Session, Depends(get_db)],
    validator: Annotated[TicketValidator, Depends(get_ticket_validator)],
    settings: SettingsDep,
) -> AuthService:
    return AuthService(validator, SessionRepository(db), settings)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


def session_required() -> HTTPException:
    return HTTPException(status_code=SESSION_REQUIRED_STATUS, detail=SESSION_REQUIRED_DETAIL)


def get_current_user(
    raw: Annotated[str | None, Depends(session_cookie)], service: AuthServiceDep
) -> AuthenticatedUser:
    """Usuario de la sesion de la cookie, o 418.

    No hay roles (confirmado): la unica distincion es con o sin sesion, asi
    que esta dependency es todo lo que hace falta para marcar un endpoint
    como "requiere sesion".
    """
    if not raw:
        raise session_required()
    try:
        return service.resolve(raw, datetime.now(UTC))
    except SessionRequiredError:
        raise session_required() from None


# Alias para que proteger un endpoint sea una anotacion y no cuatro lineas:
#
#     @router.get("/algo")
#     def algo(user: CurrentUser): ...
#
# Para proteger un router entero, en app/api/v1/router.py:
#
#     include_router(x_router, dependencies=[Depends(get_current_user)])
CurrentUser = Annotated[AuthenticatedUser, Depends(get_current_user)]
