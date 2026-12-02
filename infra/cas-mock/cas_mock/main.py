# App del CAS simulado. Ver el README de la raiz, seccion "CAS simulado".
import asyncio
import logging
import time
from collections.abc import Callable
from typing import Annotated
from urllib.parse import urlsplit, urlunsplit

import httpx
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from cas_mock import cas_xml, pages
from cas_mock.settings import Settings
from cas_mock.store import TicketStore
from cas_mock.users import PRESET_USERS, MockUser

logger = logging.getLogger("cas_mock")

# Cookie de la sesion simulada (el TGC de CAS). Las cookies no se separan por
# puerto: la del mock (localhost:8081) y la del SSE (localhost:5173) conviven
# en el mismo navegador, asi que no puede llamarse como la del SSE.
SESSION_COOKIE = "cas_mock_tgc"

_XML_MEDIA_TYPE = "application/xml;charset=UTF-8"
# Cuanto del ticket se muestra en los logs del mock.
_LOGGED_TICKET_CHARS = 8


def _ticket_hint(ticket: str) -> str:
    return f"{ticket[:_LOGGED_TICKET_CHARS]!r}..."


def _is_http_url(service: str) -> bool:
    parts = urlsplit(service)
    return parts.scheme in ("http", "https") and bool(parts.netloc)


def _with_ticket(service: str, ticket: str) -> str:
    # Se agrega al final, sin reescribir el resto: el service tiene que
    # seguir siendo textualmente el mismo que el backend manda al validar.
    separator = "&" if "?" in service else "?"
    return f"{service}{separator}ticket={ticket}"


def _slo_url(service: str, target_base: str | None) -> str:
    """URL a la que se manda el Single Logout de un service.

    Con `target_base`, se reemplaza el origen del service y se conservan path
    y query: dentro de Docker, http://localhost:5173/api/v1/auth/validate se
    alcanza como http://backend:8000/api/v1/auth/validate.
    """
    if not target_base:
        return service
    base = urlsplit(target_base)
    parts = urlsplit(service)
    return urlunsplit((base.scheme, base.netloc, parts.path, parts.query, ""))


def create_app(
    settings: Settings,
    *,
    clock: Callable[[], float] = time.monotonic,
    slo_transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    """`clock` y `slo_transport` existen para los tests (vencimiento de los
    tickets y POST del Single Logout sin red)."""
    app = FastAPI(title="CAS simulado (solo desarrollo)", docs_url=None, redoc_url=None)
    store = TicketStore(settings.ticket_ttl_seconds, clock)

    def _redirect_with_ticket(
        session_id: str, service: str, *, from_new_login: bool, status_code: int
    ) -> RedirectResponse:
        ticket = store.issue_ticket(session_id, service, from_new_login=from_new_login)
        logger.info("Ticket %s emitido para %s", _ticket_hint(ticket), service)
        return RedirectResponse(_with_ticket(service, ticket), status_code=status_code)

    @app.get("/login")
    async def login_page(request: Request, service: str | None = None) -> Response:
        if service and not _is_http_url(service):
            return HTMLResponse(pages.invalid_service(service), status_code=400)
        session_id = request.cookies.get(SESSION_COOKIE)
        session = store.get_session(session_id)
        if session is None:
            return HTMLResponse(pages.login_form(service))
        # Ya hay sesion: CAS entrega el ticket sin volver a pedir el usuario.
        # Es lo que hace que el logout del SSE tenga que cerrar tambien la de
        # CAS (ADR 0003, "Logout").
        if not service:
            return HTMLResponse(pages.logged_in(session.user.display_name))
        return _redirect_with_ticket(session_id, service, from_new_login=False, status_code=302)

    @app.post("/login")
    async def login_submit(
        request: Request,
        service: Annotated[str, Form()] = "",
        preset: Annotated[str, Form()] = "",
        user_id: Annotated[str, Form(alias="_id")] = "",
        names: Annotated[str, Form()] = "",
        last_names: Annotated[str, Form(alias="lastNames")] = "",
    ) -> Response:
        service = service.strip()
        if service and not _is_http_url(service):
            return HTMLResponse(pages.invalid_service(service), status_code=400)

        if preset:
            user = PRESET_USERS.get(preset)
            if user is None:
                return HTMLResponse(
                    pages.login_form(service, error=f"No existe el usuario de prueba {preset!r}."),
                    status_code=400,
                )
        else:
            user_id = user_id.strip()
            if not user_id:
                return HTMLResponse(
                    pages.login_form(service, error="Falta el _id."), status_code=400
                )
            user = MockUser(
                user=user_id,
                id=user_id,
                names=names.strip() or None,
                last_names=last_names.strip() or None,
            )

        # Un nuevo login reemplaza a la sesion anterior del navegador.
        store.end_session(request.cookies.get(SESSION_COOKIE))
        session_id = store.create_session(user)
        logger.info("Sesion simulada abierta para %s (_id %s)", user.user, user.id)
        if service:
            # 303: la vuelta al service tiene que ser un GET aunque esto sea un POST.
            response: Response = _redirect_with_ticket(
                session_id, service, from_new_login=True, status_code=303
            )
        else:
            response = HTMLResponse(pages.logged_in(user.display_name))
        response.set_cookie(SESSION_COOKIE, session_id, httponly=True, samesite="lax", path="/")
        return response

    async def validate(service: str | None = None, ticket: str | None = None) -> Response:
        # Como CAS, responde 200 tambien en el rechazo: el resultado va en el XML.
        if not service or not ticket:
            body = cas_xml.validation_failure(
                cas_xml.INVALID_REQUEST,
                "'service' and 'ticket' parameters are both required",
            )
            return Response(body, media_type=_XML_MEDIA_TYPE)

        issued = store.consume_ticket(ticket)
        if issued is None:
            logger.info(
                "Ticket %s rechazado: inexistente, usado o vencido",
                _ticket_hint(ticket),
            )
            body = cas_xml.validation_failure(
                cas_xml.INVALID_TICKET, f"Ticket '{ticket}' not recognized"
            )
        elif issued.service != service:
            logger.info(
                "Ticket %s rechazado: emitido para %s y validado para %s",
                _ticket_hint(ticket),
                issued.service,
                service,
            )
            body = cas_xml.validation_failure(
                cas_xml.INVALID_SERVICE,
                f"Ticket '{ticket}' does not match supplied service. The original service "
                f"was '{issued.service}' and the supplied service was '{service}'.",
            )
        else:
            logger.info("Ticket %s validado para %s", _ticket_hint(ticket), issued.user.user)
            body = cas_xml.validation_success(issued)
        return Response(body, media_type=_XML_MEDIA_TYPE)

    # El SSE usa proxyValidate (como `cas-client` de la UNC); serviceValidate
    # responde igual para service tickets.
    app.add_api_route("/p3/proxyValidate", validate, methods=["GET"])
    app.add_api_route("/p3/serviceValidate", validate, methods=["GET"])

    async def send_single_logout(tickets: list[tuple[str, str]]) -> None:
        async with httpx.AsyncClient(
            timeout=settings.slo_timeout_seconds, transport=slo_transport
        ) as client:
            await asyncio.gather(
                *(_post_logout_request(client, ticket, service) for ticket, service in tickets)
            )

    async def _post_logout_request(client: httpx.AsyncClient, ticket: str, service: str) -> None:
        url = _slo_url(service, settings.slo_target_base)
        try:
            response = await client.post(
                url, data={"logoutRequest": cas_xml.logout_request(ticket)}
            )
        except httpx.HTTPError as exc:
            # Como en CAS, un service que no responde no frena el logout.
            logger.warning(
                "Single Logout de %s a %s fallo: %s",
                _ticket_hint(ticket),
                url,
                type(exc).__name__,
            )
            return
        logger.info(
            "Single Logout de %s a %s: HTTP %d",
            _ticket_hint(ticket),
            url,
            response.status_code,
        )

    @app.get("/logout")
    async def logout(request: Request, service: str | None = None) -> Response:
        session = store.end_session(request.cookies.get(SESSION_COOKIE))
        if session is not None:
            logger.info("Sesion simulada de %s cerrada", session.user.user)
            if settings.slo_enabled and session.issued:
                await send_single_logout(session.issued)

        if service and _is_http_url(service):
            response: Response = RedirectResponse(service, status_code=302)
        else:
            response = HTMLResponse(pages.logged_out())
        response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, samesite="lax")
        return response

    return app


logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
app = create_app(Settings.from_env())
