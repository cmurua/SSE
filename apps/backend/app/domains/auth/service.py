# Sesiones de servidor iniciadas con CAS de la UNC (ver
# docs/decisions/0003-autenticacion-con-cas.md).
#
# El login es: CAS confirma el ticket, se crea una fila en `user_sessions` y
# el navegador se queda con un valor aleatorio en la cookie. Cada request
# despues se resuelve buscando esa fila. La verificacion de credenciales y el
# bloqueo por intentos fallidos (RF03) son de CAS, no del SSE.
#
# Ni la cookie ni el ticket llegan en claro al repositorio: se guarda su
# sha256, asi una copia de la base no sirve para suplantar a nadie.
from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import UTC, datetime, timedelta

import anyio
from sqlalchemy.exc import IntegrityError

from app.config.settings import Settings
from app.core.exceptions import SessionRequiredError
from app.domains.auth.cas import CasIdentity, TicketValidator
from app.domains.auth.cas.schemas import full_name
from app.domains.auth.models import UserSession
from app.domains.auth.repository import SessionRepository
from app.domains.auth.schemas import AuthenticatedUser

logger = logging.getLogger(__name__)

# Cada cuanto, como maximo, se escribe `last_seen_at`. Sin este limite, cada
# request REST seria tambien un UPDATE. El costo es que la inactividad se
# mide con hasta un minuto de error, que frente a SESSION_IDLE_MINUTES no
# cambia nada.
TOUCH_INTERVAL = timedelta(seconds=60)

# 32 bytes aleatorios: imposible de adivinar, como el id de express-session.
_SESSION_TOKEN_BYTES = 32


def hash_secret(value: str) -> str:
    """sha256 en hexadecimal: como se guardan la cookie y el ticket."""
    return hashlib.sha256(value.encode()).hexdigest()


class AuthService:
    def __init__(
        self, validator: TicketValidator, sessions: SessionRepository, settings: Settings
    ) -> None:
        self._validator = validator
        self._sessions = sessions
        self._max_age = timedelta(hours=settings.session_max_hours)
        self._idle_timeout = timedelta(minutes=settings.session_idle_minutes)

    async def login_with_ticket(self, ticket: str, ip: str) -> str:
        """Valida el ticket con CAS y abre una sesion. Devuelve el valor de la cookie.

        - CAS rechazo el ticket (invalido, vencido o ya usado):
          SessionRequiredError.
        - CAS no respondio bien: CasUnavailableError, del validador.
        """
        identity = await self._validator.validate(ticket)
        if identity is None:
            raise SessionRequiredError("CAS rechazo el ticket")
        # El repositorio es sincronico: en un hilo, para no frenar el event
        # loop (y con el, los WebSockets de tiempo real) mientras escribe.
        return await anyio.to_thread.run_sync(self._open_session, identity, ticket, ip)

    def _open_session(self, identity: CasIdentity, ticket: str, ip: str) -> str:
        now = datetime.now(UTC)
        raw = secrets.token_urlsafe(_SESSION_TOKEN_BYTES)
        try:
            self._sessions.create(
                session_hash=hash_secret(raw),
                user_id=identity.user_id,
                cas_user=identity.cas_user,
                names=identity.names,
                last_names=identity.last_names,
                service_ticket_hash=hash_secret(ticket),
                ip_address=ip,
                now=now,
                expires_at=now + self._max_age,
            )
        except IntegrityError:
            # Ya hay una sesion abierta con este ticket. CAS no deberia
            # validar dos veces el mismo, pero si pasa, el ticket ya se uso y
            # se trata como un rechazo: dos sesiones con el mismo ticket
            # dejarian una de ellas fuera del alcance del Single Logout.
            logger.warning("Se valido un ticket que ya tenia una sesion; se rechaza")
            raise SessionRequiredError("El ticket ya se uso") from None

        # Aprovecha el login, que es poco frecuente, para no acumular filas
        # de sesiones abandonadas sin cerrar.
        self._sessions.purge_expired(now)
        logger.info("Sesion abierta para %s", identity.user_id)
        return raw

    def resolve(self, raw: str, now: datetime) -> AuthenticatedUser:
        """Usuario de la sesion de esta cookie, o SessionRequiredError.

        Una sesion vencida -- por vida maxima o por inactividad -- se borra
        en el momento: no hay forma de reactivarla.
        """
        session_hash = hash_secret(raw)
        user_session = self._sessions.get(session_hash)
        if user_session is None:
            raise SessionRequiredError("La sesion no existe")

        if now >= user_session.expires_at or now - user_session.last_seen_at > self._idle_timeout:
            self._sessions.delete(session_hash)
            raise SessionRequiredError("La sesion vencio")

        if now - user_session.last_seen_at > TOUCH_INTERVAL:
            self._sessions.touch(session_hash, now)

        return _to_user(user_session)

    def end_session(self, raw: str) -> None:
        """Borra la sesion de esta cookie, si existe."""
        self._sessions.delete(hash_secret(raw))


def _to_user(user_session: UserSession) -> AuthenticatedUser:
    return AuthenticatedUser(
        session_id=user_session.id,
        id=user_session.user_id,
        names=user_session.names,
        last_names=user_session.last_names,
        full_name=full_name(user_session.names, user_session.last_names, user_session.cas_user),
    )
