# Unico punto del backend que habla con CAS (ver
# docs/decisions/0003-autenticacion-con-cas.md y docs/plan-integracion-cas.md).
# Valida service tickets contra /p3/proxyValidate (CAS 3.0), como
# `librerias/cas-client` de la UNC, y lee el aviso de Single Logout.
#
# El XML se parsea siempre con defusedxml: llega por la red (la respuesta de
# CAS, o el POST de SLO que puede mandar cualquiera), y el parser estandar
# acepta entidades y DTDs que permiten agotar memoria o leer archivos locales.
import logging
from collections.abc import Mapping
from typing import Protocol
from xml.etree.ElementTree import Element, ParseError

import httpx
from defusedxml import DefusedXmlException
from defusedxml import ElementTree as SafeET

from app.config.settings import Settings
from app.core.exceptions import CasUnavailableError
from app.domains.auth.cas.schemas import CasIdentity

logger = logging.getLogger(__name__)

# Nombre del parametro de query con el que viaja el ticket, tanto hacia CAS
# como en la vuelta de CAS al SSE. Hay que enmascararlo en los logs: un ticket
# sin usar alcanza para abrir una sesion a nombre de otro.
TICKET_QUERY_PARAM = "ticket"
SERVICE_TICKET_PREFIX = "ST-"
VALIDATE_PATH = "/p3/proxyValidate"

CAS_NS = {"cas": "http://www.yale.edu/tp/cas"}
SAML_PROTOCOL_NS = {"samlp": "urn:oasis:names:tc:SAML:2.0:protocol"}
_SERVICE_RESPONSE_TAG = f"{{{CAS_NS['cas']}}}serviceResponse"
_LOGOUT_REQUEST_TAG = f"{{{SAML_PROTOCOL_NS['samlp']}}}LogoutRequest"

# Cuanto del ticket se puede mostrar en un log: alcanza para correlacionar
# con los logs de CAS sin que sirva para reusarlo.
_LOGGED_TICKET_CHARS = 8


def _ticket_hint(ticket: str) -> str:
    # repr: si el ticket no tiene formato valido es texto arbitrario del
    # usuario, y un salto de linea podria falsificar una linea de log.
    return f"{ticket[:_LOGGED_TICKET_CHARS]!r}..."


class TicketValidator(Protocol):
    async def validate(self, ticket: str) -> CasIdentity | None:
        """Identidad del dueno del ticket, o None si CAS lo rechazo.

        Lanza CasUnavailableError si no se pudo obtener una respuesta valida
        de CAS: eso no es culpa del usuario y se informa distinto.
        """
        ...


class CasTicketValidator:
    """Valida service tickets contra el servidor CAS configurado.

    `client` existe para los tests (httpx.MockTransport). Sin el, cada
    validacion abre y cierra su propio cliente: los logins son pocos y asi no
    hay un cliente que atar al ciclo de vida de la app.
    """

    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None) -> None:
        base_url = (settings.cas_internal_url or settings.cas_url).rstrip("/")
        self._validate_url = f"{base_url}{VALIDATE_PATH}"
        # Tiene que ser textualmente la misma service URL que se mando al
        # /login de CAS, o CAS responde INVALID_SERVICE.
        self._service_url = settings.cas_validate_url
        self._timeout = settings.cas_timeout_seconds
        self._client = client

    async def validate(self, ticket: str) -> CasIdentity | None:
        # Un ticket que no es un service ticket no puede ser valido: no tiene
        # sentido gastar una llamada a CAS.
        if not ticket or not ticket.startswith(SERVICE_TICKET_PREFIX):
            logger.info(
                "Ticket CAS con formato invalido (%s); no se consulta a CAS", _ticket_hint(ticket)
            )
            return None

        body = await self._fetch(ticket)
        return self._parse_response(body, ticket)

    async def _fetch(self, ticket: str) -> bytes:
        params = {"service": self._service_url, TICKET_QUERY_PARAM: ticket}
        try:
            if self._client is not None:
                response = await self._client.get(
                    self._validate_url, params=params, timeout=self._timeout
                )
            else:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    response = await client.get(self._validate_url, params=params)
        except httpx.HTTPError as exc:
            # Solo el tipo de error y la URL sin query: el mensaje de algunas
            # excepciones de httpx incluye la URL, y con ella el ticket.
            logger.warning(
                "CAS (%s) no respondio al validar %s: %s",
                self._validate_url,
                _ticket_hint(ticket),
                type(exc).__name__,
            )
            raise CasUnavailableError(f"CAS no respondio: {type(exc).__name__}") from None

        if response.status_code != 200:
            logger.warning(
                "CAS respondio %d al validar %s", response.status_code, _ticket_hint(ticket)
            )
            raise CasUnavailableError(f"CAS respondio {response.status_code}")
        # Los bytes y no `response.text`: asi manda el encoding que declara el
        # XML, y no el charset del header HTTP, que puede faltar o no coincidir.
        # Con `text`, un nombre con tildes o enie podria llegar roto.
        return response.content

    def _parse_response(self, body: bytes, ticket: str) -> CasIdentity | None:
        try:
            root = SafeET.fromstring(body)
        except (ParseError, DefusedXmlException) as exc:
            logger.warning(
                "Respuesta de CAS ilegible al validar %s: %s",
                _ticket_hint(ticket),
                type(exc).__name__,
            )
            raise CasUnavailableError("La respuesta de CAS no es XML valido") from None

        if root.tag != _SERVICE_RESPONSE_TAG:
            logger.warning(
                "Respuesta de CAS inesperada al validar %s: %s", _ticket_hint(ticket), root.tag
            )
            raise CasUnavailableError("La respuesta de CAS no es una respuesta de validacion")

        failure = root.find("cas:authenticationFailure", CAS_NS)
        if failure is not None:
            # Solo el code: el texto del rechazo suele repetir el ticket entero.
            logger.info(
                "CAS rechazo el ticket %s: %s",
                _ticket_hint(ticket),
                failure.get("code", "sin code"),
            )
            return None

        success = root.find("cas:authenticationSuccess", CAS_NS)
        if success is None:
            logger.warning(
                "Respuesta de CAS sin exito ni rechazo al validar %s", _ticket_hint(ticket)
            )
            raise CasUnavailableError("La respuesta de CAS no es una respuesta de validacion")

        cas_user = _text(success.find("cas:user", CAS_NS))
        attributes = success.find("cas:attributes", CAS_NS)
        user_id = _first_attribute(attributes, "_id")
        if cas_user is None or user_id is None:
            # CAS autentico a la persona pero no nos da con que identificarla:
            # el service no tiene liberado el atributo `_id` (o no es CAS 3.0).
            # Reintentar no lo arregla; lo tiene que resolver quien administra
            # el registro del service en CAS.
            logger.error(
                "CAS valido el ticket %s pero la respuesta no trae %s: revisar los atributos "
                "liberados para el service %s",
                _ticket_hint(ticket),
                "cas:user" if cas_user is None else "el atributo _id",
                self._service_url,
            )
            raise CasUnavailableError("La respuesta de CAS no trae la identidad del usuario")

        return CasIdentity(
            user_id=user_id,
            cas_user=cas_user,
            names=_first_attribute(attributes, "names"),
            last_names=_first_attribute(attributes, "lastNames"),
        )


def _text(element: Element | None) -> str | None:
    """Texto del elemento sin espacios alrededor; None si falta o esta vacio."""
    if element is None or element.text is None:
        return None
    return element.text.strip() or None


def _first_attribute(attributes: Element | None, name: str) -> str | None:
    # Los atributos de CAS son multivaluados: un atributo con varios valores
    # llega como el mismo elemento repetido. `find` devuelve el primero.
    if attributes is None:
        return None
    return _text(attributes.find(f"cas:{name}", CAS_NS))


def parse_logout_request(value: str) -> str | None:
    """Service ticket que anuncia un Single Logout, o None si no se entiende.

    `value` es el campo `logoutRequest` del POST que manda CAS: un
    `samlp:LogoutRequest` cuyo `samlp:SessionIndex` es el ticket con el que
    se creo la sesion a cerrar.
    """
    try:
        root = SafeET.fromstring(value)
    except (ParseError, DefusedXmlException) as exc:
        logger.warning("logoutRequest ilegible: %s", type(exc).__name__)
        return None
    if root.tag != _LOGOUT_REQUEST_TAG:
        logger.warning("logoutRequest inesperado: %s", root.tag)
        return None
    return _text(root.find("samlp:SessionIndex", SAML_PROTOCOL_NS))


class FakeTicketValidator:
    """Validador en memoria para tests.

    Cada ticket sirve una sola vez, como en CAS. Un ticket ausente es un
    rechazo (None); uno mapeado a una excepcion la lanza, para simular a CAS
    caido con CasUnavailableError.
    """

    def __init__(self, tickets: Mapping[str, CasIdentity | Exception]) -> None:
        self._tickets = dict(tickets)

    async def validate(self, ticket: str) -> CasIdentity | None:
        outcome = self._tickets.pop(ticket, None)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome
