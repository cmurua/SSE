# Cliente de CAS de la UNC: validacion de service tickets y lectura del aviso
# de Single Logout. Es la unica pieza del backend que habla con CAS; el resto
# depende del protocolo TicketValidator.
from app.domains.auth.cas.schemas import CasIdentity
from app.domains.auth.cas.validator import (
    TICKET_QUERY_PARAM,
    CasTicketValidator,
    FakeTicketValidator,
    TicketValidator,
    parse_logout_request,
)

__all__ = [
    "TICKET_QUERY_PARAM",
    "CasIdentity",
    "CasTicketValidator",
    "FakeTicketValidator",
    "TicketValidator",
    "parse_logout_request",
]
