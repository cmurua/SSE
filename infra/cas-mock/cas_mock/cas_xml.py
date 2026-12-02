# Documentos XML que intercambia CAS: la respuesta de validacion (CAS 3.0) y
# el logoutRequest SAML del Single Logout. Copian la forma de los de Apereo
# CAS, que es lo que lee app/domains/auth/cas/validator.py en el backend: si
# el mock se aparta, el SSE se probaria contra algo que el real no manda.
import secrets
from datetime import UTC, datetime
from xml.sax.saxutils import escape, quoteattr

from cas_mock.store import ServiceTicket

CAS_NS = "http://www.yale.edu/tp/cas"
SAML_PROTOCOL_NS = "urn:oasis:names:tc:SAML:2.0:protocol"
SAML_ASSERTION_NS = "urn:oasis:names:tc:SAML:2.0:assertion"

# Codigos de rechazo del protocolo CAS 3.0 que puede devolver el mock.
INVALID_REQUEST = "INVALID_REQUEST"
INVALID_TICKET = "INVALID_TICKET"
INVALID_SERVICE = "INVALID_SERVICE"


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _element(name: str, value: str) -> str:
    return f"<cas:{name}>{escape(value)}</cas:{name}>"


def validation_success(ticket: ServiceTicket) -> str:
    user = ticket.user
    # Los tres primeros los agrega Apereo CAS a toda validacion; el SSE no los
    # usa, pero estan para que la respuesta sea la misma que la del real.
    attributes = [
        _element("authenticationDate", _iso(ticket.authenticated_at)),
        _element("longTermAuthenticationRequestTokenUsed", "false"),
        _element("isFromNewLogin", "true" if ticket.from_new_login else "false"),
        _element("_id", user.id),
    ]
    # Un atributo sin valor no se manda (CAS no manda elementos vacios): asi
    # se prueba el caso en que CAS no libera `names` ni `lastNames`.
    if user.names:
        attributes.append(_element("names", user.names))
    if user.last_names:
        attributes.append(_element("lastNames", user.last_names))
    return (
        f"<cas:serviceResponse xmlns:cas={quoteattr(CAS_NS)}>\n"
        "    <cas:authenticationSuccess>\n"
        f"        {_element('user', user.user)}\n"
        "        <cas:attributes>\n"
        + "".join(f"            {attribute}\n" for attribute in attributes)
        + "        </cas:attributes>\n"
        "    </cas:authenticationSuccess>\n"
        "</cas:serviceResponse>\n"
    )


def validation_failure(code: str, message: str) -> str:
    return (
        f"<cas:serviceResponse xmlns:cas={quoteattr(CAS_NS)}>\n"
        f"    <cas:authenticationFailure code={quoteattr(code)}>"
        f"{escape(message)}</cas:authenticationFailure>\n"
        "</cas:serviceResponse>\n"
    )


def logout_request(ticket: str) -> str:
    """logoutRequest SAML que CAS manda a cada service al cerrar la sesion.

    El service reconoce la sesion a cerrar por el ticket en SessionIndex.
    """
    return (
        f"<samlp:LogoutRequest xmlns:samlp={quoteattr(SAML_PROTOCOL_NS)} "
        f"xmlns:saml={quoteattr(SAML_ASSERTION_NS)} "
        f'ID="LR-{secrets.token_hex(12)}" Version="2.0" '
        f'IssueInstant="{_iso(datetime.now(UTC))}">'
        "<saml:NameID>@NOT_USED@</saml:NameID>"
        f"<samlp:SessionIndex>{escape(ticket)}</samlp:SessionIndex>"
        "</samlp:LogoutRequest>"
    )
