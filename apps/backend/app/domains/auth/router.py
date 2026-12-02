# Endpoints: GET /login, GET /validate y GET /me. El inicio de sesion es con
# CAS de la UNC, como `librerias/cas-client` (ver
# docs/decisions/0003-autenticacion-con-cas.md):
#
#   1. El navegador navega a /login?to=<ruta>; si no tiene sesion, se lo
#      manda a CAS con la service URL del SSE ({CAS_SERVICE_URL}/api/v1/auth/validate).
#   2. CAS vuelve a /validate?ticket=ST-...; el backend valida el ticket, abre
#      la sesion de servidor y deja la cookie.
#
# El ticket solo pasa por el backend: el frontend no ve ni el ticket ni un
# token, y no tiene pagina de callback. Los dos primeros endpoints son
# navegaciones, no fetch: responden redirecciones.
#
# No hay roles ni lista de usuarios (ADR 0003): puede entrar toda persona que
# CAS autentique.
from datetime import UTC, datetime
from urllib.parse import quote, unquote, urlsplit

from fastapi import APIRouter, Request, status
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool

from app.config.settings import Settings
from app.core.exceptions import CasUnavailableError, SessionRequiredError
from app.domains.audit.dependencies import ClientIp
from app.domains.auth.dependencies import AuthServiceDep, CurrentUser, SettingsDep
from app.domains.auth.schemas import AuthenticatedUser

router = APIRouter()

# Ruta a la que se vuelve despues de pasar por CAS. Viaja en una cookie y no
# en la service URL porque CAS compara la service textualmente: tiene que
# ser siempre la misma, la que se registro en PSI.
RETURN_TO_COOKIE = "sse_return_to"
# Solo la necesitan /login (que la escribe) y /validate (que la lee).
AUTH_COOKIE_PATH = "/api/v1/auth"
# Lo que puede tardar alguien en escribir usuario y contrasena en CAS.
RETURN_TO_MAX_AGE_SECONDS = 600

DEFAULT_RETURN_PATH = "/"
# Pantalla de login del SPA. Relativas: el SPA y la API comparten origen.
LOGIN_PATH = "/login"
LOGIN_REJECTED = "/login?error=cas_rejected"
LOGIN_UNAVAILABLE = "/login?error=cas_unavailable"

def safe_return_path(to: str | None) -> str:
    """`to` si es una ruta del SPA; si no, `/`.

    Evita que /login sirva de redireccion abierta: con `to=//sitio.com` o
    `to=https://sitio.com`, el link "ingresar al SSE" terminaria en otro
    sitio despues de un login real.

    - Tiene que empezar con una sola `/` (`//sitio.com` es otro host).
    - Sin `\\` ni caracteres de control: los navegadores leen `/\\sitio.com`
      como `//sitio.com`.
    - Sin segmentos `.` o `..`, ni siquiera codificados: el navegador los
      resuelve y `/x/../api/...` termina en la API.
    - Nada bajo `/api`: se vuelve a una pantalla, no a un endpoint.
    """
    if not to or not to.startswith("/") or to.startswith("//"):
        return DEFAULT_RETURN_PATH
    if any(char == "\\" or ord(char) < 0x20 or ord(char) == 0x7F for char in to):
        return DEFAULT_RETURN_PATH
    segments = unquote(urlsplit(to).path).split("/")
    if any(segment in (".", "..") for segment in segments):
        return DEFAULT_RETURN_PATH
    if len(segments) > 1 and segments[1] == "api":
        return DEFAULT_RETURN_PATH
    return to


def cas_login_url(settings: Settings) -> str:
    service = quote(settings.cas_validate_url, safe="")
    return f"{settings.cas_url.rstrip('/')}/login?service={service}"


def _redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=status.HTTP_302_FOUND)


# status_code en el decorador: si no, el OpenAPI documenta el 307 por defecto
# de RedirectResponse, que no es lo que responden.
@router.get("/login", response_class=RedirectResponse, status_code=status.HTTP_302_FOUND)
def login(
    request: Request,
    service: AuthServiceDep,
    settings: SettingsDep,
    to: str | None = None,
) -> RedirectResponse:
    """Inicia el login: manda al navegador a CAS, o directo a `to` si ya tiene sesion."""
    return_to = safe_return_path(to)

    raw = request.cookies.get(settings.session_cookie_name)
    if raw:
        try:
            service.resolve(raw, datetime.now(UTC))
        except SessionRequiredError:
            pass
        else:
            return _redirect(return_to)

    response = _redirect(cas_login_url(settings))
    response.set_cookie(
        RETURN_TO_COOKIE,
        # Codificada: una ruta puede traer `;`, `,` o espacios, que no van
        # sueltos en una cookie.
        quote(return_to, safe=""),
        max_age=RETURN_TO_MAX_AGE_SECONDS,
        path=AUTH_COOKIE_PATH,
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )
    return response


@router.get("/validate", response_class=RedirectResponse, status_code=status.HTTP_302_FOUND)
async def validate(
    request: Request,
    service: AuthServiceDep,
    settings: SettingsDep,
    ip: ClientIp,
    ticket: str | None = None,
) -> RedirectResponse:
    """Vuelta de CAS: valida el ticket, abre la sesion y vuelve a la ruta pedida.

    Si falla, vuelve a la pantalla de login con el motivo en `error`:
    `cas_rejected` (ticket invalido, vencido o ya usado) o `cas_unavailable`
    (CAS no respondio).
    """
    if not ticket:
        return _redirect(LOGIN_PATH)

    try:
        raw = await service.login_with_ticket(ticket, ip)
    except SessionRequiredError:
        return _redirect(LOGIN_REJECTED)
    except CasUnavailableError:
        return _redirect(LOGIN_UNAVAILABLE)

    # Un login nuevo reemplaza a la sesion que tuviera el navegador: si no,
    # la anterior quedaria viva en la base, sin cookie que la use.
    previous = request.cookies.get(settings.session_cookie_name)
    if previous:
        await run_in_threadpool(service.end_session, previous)

    # Se vuelve a sanear: la cookie llega del navegador como cualquier otro
    # dato del request.
    return_to = safe_return_path(unquote(request.cookies.get(RETURN_TO_COOKIE, "")))
    response = _redirect(return_to)
    # Sin max_age: cookie de sesion del navegador, como en los templates de
    # la UNC. El vencimiento real lo decide la fila en user_sessions.
    response.set_cookie(
        settings.session_cookie_name,
        raw,
        path="/",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )
    response.delete_cookie(
        RETURN_TO_COOKIE,
        path=AUTH_COOKIE_PATH,
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )
    return response


@router.get("/me")
def me(user: CurrentUser) -> AuthenticatedUser:
    """Usuario de la sesion. Sin sesion, 418.

    Al frontend le sirve para saber si hay sesion al cargar, sin tener que
    adivinarlo con un request de negocio.
    """
    return user
