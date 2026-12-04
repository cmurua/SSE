# Endpoints: GET /login, GET /validate, POST /validate, GET /me,
# POST /activity y GET /logout.
# El inicio de sesion es con CAS de la UNC, como `librerias/cas-client` (ver
# docs/decisions/0003-autenticacion-con-cas.md):
#
#   1. El navegador navega a /login?to=<ruta>; si no tiene sesion, se lo
#      manda a CAS con la service URL del SSE ({CAS_SERVICE_URL}/api/v1/auth/validate).
#   2. CAS vuelve a /validate?ticket=ST-...; el backend valida el ticket, abre
#      la sesion de servidor y deja la cookie.
#   3. /logout cierra la sesion del SSE y manda al navegador al /logout de
#      CAS, que cierra la de CAS: si no, el proximo login entraria sin pedir
#      la contrasena.
#   4. Si la sesion de CAS se cierra desde otro sistema, CAS avisa con un POST
#      a la misma service URL (Single Logout) y se cierra la del SSE.
#
# El ticket solo pasa por el backend: el frontend no ve ni el ticket ni un
# token, y no tiene pagina de callback. /login, GET /validate y /logout son
# navegaciones, no fetch: responden redirecciones.
#
# Cerrar una sesion corta tambien sus WebSockets (app/websocket/sessions.py):
# un WebSocket solo se autentica en el handshake.
#
# El login (exitoso o no), el logout y el Single Logout quedan en
# `audit_logs` con la IP de get_client_ip(); lo escribe AuthService.
#
# Cierre por inactividad (docs/decisions/0007-inactividad-de-sesion.md): solo
# POST /activity extiende la sesion. Cuando vence, el navegador navega a
# /logout?reason=idle, que es el logout de siempre (cierra tambien CAS) y
# vuelve a /login?reason=idle para que el SPA muestre el motivo.
#
# No hay roles ni lista de usuarios (ADR 0003): puede entrar toda persona que
# CAS autentique.
import logging
from datetime import UTC, datetime
from functools import partial
from typing import Annotated
from urllib.parse import parse_qs, quote, unquote, urlsplit

from fastapi import APIRouter, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool

from app.config.settings import Settings
from app.core.exceptions import (
    CasUnavailableError,
    SessionIdleError,
    SessionRequiredError,
)
from app.domains.audit.dependencies import ClientIp
from app.domains.auth.cas import parse_logout_request
from app.domains.auth.dependencies import AuthServiceDep, CurrentUser, SettingsDep
from app.domains.auth.schemas import Me
from app.websocket.sessions import close_session_sockets

logger = logging.getLogger(__name__)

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

# Unico valor de `reason` que tiene efecto en /logout: el cierre por
# inactividad. Viaja hasta la pantalla de login del SPA.
LOGOUT_REASON_IDLE = "idle"
# /login con una sesion que vencio por inactividad: tiene que cerrar tambien
# la sesion de CAS (ADR 0007, D2), asi que pasa por el logout. Fijo como la
# service URL (Settings.cas_validate_url): es el prefijo con el que se monta
# este router.
LOGOUT_IDLE_PATH = f"/api/v1/auth/logout?reason={LOGOUT_REASON_IDLE}"

# Campo del formulario del Single Logout (protocolo CAS, apendice C).
LOGOUT_REQUEST_FIELD = "logoutRequest"
# El POST de CAS trae un solo campo. Tope para que parse_qs no arme un dict
# enorme con un cuerpo hecho a proposito: el endpoint es publico.
LOGOUT_REQUEST_MAX_FIELDS = 10
# Y tope de tamano, por lo mismo: un logoutRequest real ocupa unos cientos de
# bytes, y sin tope el cuerpo entero se cargaba en memoria antes de mirarlo.
LOGOUT_REQUEST_MAX_BYTES = 64 * 1024

# Valores de Sec-Fetch-Site de una navegacion que empezo en otro sitio. El
# navegador pone el header y una pagina no lo puede falsificar (Fetch
# Metadata). "same-site" incluye a cualquier otro sistema bajo unc.edu.ar.
CROSS_SITE_FETCH = frozenset({"cross-site", "same-site"})


def started_elsewhere(request: Request) -> bool:
    """Si la navegacion la inicio una pagina de otro sitio (o de otro
    sistema de la UNC), segun Sec-Fetch-Site.

    Sin el header (curl, navegadores viejos) se da por propia: el header es
    una defensa extra, no un requisito.
    """
    return request.headers.get("sec-fetch-site") in CROSS_SITE_FETCH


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


async def read_limited_body(request: Request, max_bytes: int) -> bytes | None:
    """El cuerpo del request, o None si pasa de `max_bytes`.

    Se corta apenas se pasa, sin terminar de leerlo: con `request.body()` el
    cuerpo entero se cargaba en memoria antes de poder mirarlo.
    """
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > max_bytes:
        return None
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > max_bytes:
            return None
    return bytes(body)


def cas_login_url(settings: Settings) -> str:
    service = quote(settings.cas_validate_url, safe="")
    return f"{settings.cas_url.rstrip('/')}/login?service={service}"


def cas_logout_url(settings: Settings, *, idle: bool = False) -> str:
    """/logout de CAS, que despues vuelve a la pantalla de login del SPA.

    Con `idle`, vuelve a `/login?reason=idle`: el SPA muestra que la sesion
    se cerro por inactividad.
    """
    login = f"{settings.cas_service_url}{LOGIN_PATH}"
    if idle:
        login = f"{login}?reason={LOGOUT_REASON_IDLE}"
    service = quote(login, safe="")
    return f"{settings.cas_url.rstrip('/')}/logout?service={service}"


def _redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=status.HTTP_302_FOUND)


# status_code en el decorador: si no, el OpenAPI documenta el 307 por defecto
# de RedirectResponse, que no es lo que responden.
@router.get("/login", response_class=RedirectResponse, status_code=status.HTTP_302_FOUND)
def login(
    request: Request,
    service: AuthServiceDep,
    settings: SettingsDep,
    ip: ClientIp,
    to: str | None = None,
) -> RedirectResponse:
    """Inicia el login: manda al navegador a CAS, o directo a `to` si ya tiene sesion.

    Si la sesion vencio por inactividad, manda al logout con `reason=idle`:
    la sesion de CAS sigue abierta, y pasar directo por CAS entraria sin
    pedir la contrasena.
    """
    return_to = safe_return_path(to)

    raw = request.cookies.get(settings.session_cookie_name)
    if raw:
        try:
            service.resolve(raw, datetime.now(UTC), ip)
        except SessionIdleError:
            return _redirect(LOGOUT_IDLE_PATH)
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
    `cas_rejected` (ticket invalido, vencido o ya usado, o un login que no
    empezo en este navegador) o `cas_unavailable` (CAS no respondio).

    Solo acepta el ticket si el login empezo en este navegador, con GET
    /login: es lo que deja la cookie de la ruta de vuelta. Sin esto, un link
    a esta URL con un ticket de otra persona (CSRF de login) cerraba la
    sesion de quien lo abria y lo dejaba adentro con la cuenta ajena. La
    service URL de CAS es fija, asi que no puede llevar un `state`: la
    cookie es la unica forma de atar la vuelta a la ida.
    """
    if not ticket:
        return _redirect(LOGIN_PATH)

    return_to_cookie = request.cookies.get(RETURN_TO_COOKIE)
    if not return_to_cookie:
        # Sin consultar a CAS ni auditar: el ticket no se usa, y sigue
        # sirviendo para nada mas (CAS lo da por vencido a los segundos).
        logger.warning("Vuelta de CAS sin login iniciado en este navegador; se ignora el ticket")
        return _redirect(LOGIN_REJECTED)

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
        previous_id = await run_in_threadpool(service.end_session, previous)
        await close_session_sockets(previous_id)

    # Se vuelve a sanear: la cookie llega del navegador como cualquier otro
    # dato del request.
    return_to = safe_return_path(unquote(return_to_cookie))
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
def me(user: CurrentUser, settings: SettingsDep) -> Me:
    """Usuario de la sesion y su tiempo de inactividad. Sin sesion, 418.

    Al frontend le sirve para saber si hay sesion al cargar, sin tener que
    adivinarlo con un request de negocio, y con que tiempo contar la
    inactividad (`idle_timeout_seconds`).
    """
    return Me(
        **user.model_dump(),
        session_id=user.session_id,
        idle_timeout_seconds=settings.session_idle_minutes * 60,
    )


@router.post("/activity", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def activity(user: CurrentUser, service: AuthServiceDep) -> Response:
    """Actividad del usuario: es lo unico que extiende la sesion (ADR 0007).

    La manda el SPA, como mucho una vez por minuto, cuando la persona
    interactua con la pagina o mira Tiempo Real en vivo con la pestana
    visible. Las demas requests no cuentan: el SPA las hace solo.

    Un aviso a menos de 30 s del ultimo que se guardo se descarta y responde
    204 igual: es un tope contra un cliente en loop, no un error. Si la
    sesion ya vencio por inactividad, 418 con `code = "session_idle"`.
    """
    service.record_activity(user.session_id, datetime.now(UTC))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/validate",
    status_code=status.HTTP_200_OK,
    response_class=Response,
    responses={
        status.HTTP_200_OK: {"description": "Se cerro la sesion abierta con ese ticket."},
        status.HTTP_202_ACCEPTED: {
            "description": "No habia sesion para ese ticket, el aviso no se entendio "
            "o el Single Logout esta deshabilitado."
        },
        status.HTTP_413_CONTENT_TOO_LARGE: {
            "description": "El cuerpo pasa el tope (LOGOUT_REQUEST_MAX_BYTES)."
        },
    },
)
async def single_logout(
    request: Request, service: AuthServiceDep, settings: SettingsDep, ip: ClientIp
) -> Response:
    """Single Logout: CAS avisa que se cerro la sesion abierta con un ticket.

    Lo manda el servidor de CAS, no el navegador: no exige sesion ni el
    header X-Client-Ajax (ver CSRF_EXEMPT en app/main.py). Mismo path que
    GET /validate porque CAS lo manda a la service URL.

    El cuerpo se lee crudo y no con `Form()`: es un solo campo, y asi no hace
    falta python-multipart.

    Queda en la auditoria (`slo`) solo si se cerro una sesion, con la IP del
    servidor de CAS: el aviso no pasa por el navegador.
    """
    if not settings.cas_slo_enabled:
        return Response(status_code=status.HTTP_202_ACCEPTED)

    body = await read_limited_body(request, LOGOUT_REQUEST_MAX_BYTES)
    if body is None:
        logger.warning(
            "Single Logout con un cuerpo de mas de %d bytes; se ignora", LOGOUT_REQUEST_MAX_BYTES
        )
        return Response(status_code=status.HTTP_413_CONTENT_TOO_LARGE)
    try:
        fields = parse_qs(body.decode(), max_num_fields=LOGOUT_REQUEST_MAX_FIELDS)
    except (UnicodeDecodeError, ValueError):
        logger.warning("Single Logout con un cuerpo ilegible; se ignora")
        return Response(status_code=status.HTTP_202_ACCEPTED)

    values = fields.get(LOGOUT_REQUEST_FIELD)
    ticket = parse_logout_request(values[0]) if values else None
    if not ticket:
        return Response(status_code=status.HTTP_202_ACCEPTED)

    session_id = await run_in_threadpool(service.end_session_by_ticket, ticket, ip)
    if session_id is None:
        return Response(status_code=status.HTTP_202_ACCEPTED)
    await close_session_sockets(session_id)
    return Response(status_code=status.HTTP_200_OK)


@router.get("/logout", response_class=RedirectResponse, status_code=status.HTTP_302_FOUND)
async def logout(
    request: Request,
    service: AuthServiceDep,
    settings: SettingsDep,
    ip: ClientIp,
    reason: Annotated[
        str | None,
        Query(
            description="`idle` para el cierre por inactividad: CAS vuelve a "
            "`/login?reason=idle`. Cualquier otro valor se ignora."
        ),
    ] = None,
) -> RedirectResponse:
    """Cierra la sesion del SSE y la de CAS. No exige sesion: es idempotente.

    Es una navegacion, no un fetch: el navegador tiene que llegar al /logout
    de CAS para que se borre la cookie de CAS. Si solo se cerrara la sesion
    del SSE, el proximo login entraria directo, sin pedir la contrasena.

    Queda en la auditoria (`logout`) aun sin sesion, sin usuario. Con
    `reason=idle`, con `detail = idle`.

    Una navegacion que empezo en otro sitio (Sec-Fetch-Site) no cierra
    nada: vuelve al inicio del SSE. Si no, cualquier pagina, incluida la de
    otro sistema de la UNC, podia cerrar la sesion con un link o una
    redireccion (CSRF de logout).
    """
    if started_elsewhere(request):
        logger.info(
            "Logout pedido desde otro sitio (%s); se ignora", request.headers["sec-fetch-site"]
        )
        return _redirect(DEFAULT_RETURN_PATH)

    idle = reason == LOGOUT_REASON_IDLE
    raw = request.cookies.get(settings.session_cookie_name)
    session_id = await run_in_threadpool(partial(service.logout, raw, ip, idle=idle))
    if session_id is not None:
        await close_session_sockets(session_id)

    response = _redirect(cas_logout_url(settings, idle=idle))
    # Con los mismos atributos con los que se creo: si no, el navegador la
    # considera otra cookie y la original sigue ahi.
    response.delete_cookie(
        settings.session_cookie_name,
        path="/",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )
    return response
