# Estado del mock, en memoria: sesiones simuladas (el TGT de CAS) y service
# tickets. Se pierde al reiniciar el contenedor, igual que un CAS sin
# registro persistente; para desarrollo alcanza.
#
# Solo lo usan endpoints `async`, que corren en un unico event loop: no hace
# falta lock.
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from cas_mock.users import MockUser

SERVICE_TICKET_PREFIX = "ST-"
SESSION_PREFIX = "TGT-"


@dataclass
class MockSession:
    user: MockUser
    authenticated_at: datetime
    # (ticket, service) de cada ticket emitido en esta sesion, validado o no.
    # Es lo que /logout recorre para el Single Logout. Como Apereo CAS, que
    # anota el service al emitir el ticket, se avisa por todos: el service
    # ignora el aviso de un ticket con el que no abrio ninguna sesion.
    issued: list[tuple[str, str]] = field(default_factory=list)


@dataclass(frozen=True)
class ServiceTicket:
    service: str
    session_id: str
    user: MockUser
    authenticated_at: datetime
    # True si el ticket sale de completar el formulario; False si sale de una
    # sesion ya abierta (el atributo isFromNewLogin de CAS).
    from_new_login: bool
    expires_at: float


class TicketStore:
    def __init__(self, ticket_ttl_seconds: float, clock: Callable[[], float]) -> None:
        self._ttl = ticket_ttl_seconds
        self._clock = clock
        self._sessions: dict[str, MockSession] = {}
        self._tickets: dict[str, ServiceTicket] = {}

    def create_session(self, user: MockUser) -> str:
        session_id = f"{SESSION_PREFIX}{secrets.token_urlsafe(32)}"
        self._sessions[session_id] = MockSession(user=user, authenticated_at=datetime.now(UTC))
        return session_id

    def get_session(self, session_id: str | None) -> MockSession | None:
        if not session_id:
            return None
        return self._sessions.get(session_id)

    def issue_ticket(self, session_id: str, service: str, *, from_new_login: bool) -> str:
        session = self._sessions[session_id]
        self._purge_expired()
        ticket = f"{SERVICE_TICKET_PREFIX}{secrets.token_urlsafe(24)}"
        self._tickets[ticket] = ServiceTicket(
            service=service,
            session_id=session_id,
            user=session.user,
            authenticated_at=session.authenticated_at,
            from_new_login=from_new_login,
            expires_at=self._clock() + self._ttl,
        )
        session.issued.append((ticket, service))
        return ticket

    def consume_ticket(self, ticket: str) -> ServiceTicket | None:
        """Saca el ticket del registro: cada ticket se valida una sola vez.

        Se saca aunque la validacion despues falle (por ejemplo, por service
        distinto), como hace CAS: un ticket que se intento usar mal ya no
        sirve. None si no existe, ya se uso o vencio.
        """
        issued = self._tickets.pop(ticket, None)
        if issued is None or self._clock() >= issued.expires_at:
            return None
        return issued

    def end_session(self, session_id: str | None) -> MockSession | None:
        """Cierra la sesion simulada y anula sus tickets sin validar."""
        if not session_id:
            return None
        session = self._sessions.pop(session_id, None)
        if session is not None:
            for ticket, _service in session.issued:
                self._tickets.pop(ticket, None)
        return session

    def _purge_expired(self) -> None:
        now = self._clock()
        for ticket in [t for t, issued in self._tickets.items() if now >= issued.expires_at]:
            del self._tickets[ticket]
