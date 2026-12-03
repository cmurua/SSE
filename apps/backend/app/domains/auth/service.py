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
#
# Cada login, logout y Single Logout queda en `audit_logs` (postcondicion del
# CU01, RNF03), con el `_id` de CAS cuando se conoce. Si la auditoria falla,
# el acceso sigue: AuditService lo loguea y no lanza.
from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import UTC, datetime, timedelta

import anyio
from sqlalchemy.exc import IntegrityError

from app.config.settings import Settings
from app.core.exceptions import CasUnavailableError, SessionRequiredError
from app.domains.audit.service import (
    ACTION_LOGOUT,
    ACTION_SLO,
    DETAIL_CAS_UNAVAILABLE,
    DETAIL_INVALID_TICKET,
    AuditService,
)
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
        self,
        validator: TicketValidator,
        sessions: SessionRepository,
        audit: AuditService,
        settings: Settings,
    ) -> None:
        self._validator = validator
        self._sessions = sessions
        self._audit = audit
        self._max_age = timedelta(hours=settings.session_max_hours)
        self._idle_timeout = timedelta(minutes=settings.session_idle_minutes)

    async def login_with_ticket(self, ticket: str, ip: str) -> str:
        """Valida el ticket con CAS y abre una sesion. Devuelve el valor de la cookie.

        - CAS rechazo el ticket (invalido, vencido o ya usado):
          SessionRequiredError.
        - CAS no respondio bien: CasUnavailableError, del validador.

        Los tres casos quedan en la auditoria. En los fallos no hay usuario:
        CAS no confirmo a nadie.
        """
        # Los repositorios son sincronicos: en un hilo, para no frenar el
        # event loop (y con el, los WebSockets de tiempo real) mientras
        # escriben.
        try:
            identity = await self._validator.validate(ticket)
        except CasUnavailableError:
            await anyio.to_thread.run_sync(self._log_failed_login, ip, DETAIL_CAS_UNAVAILABLE)
            raise
        if identity is None:
            await anyio.to_thread.run_sync(self._log_failed_login, ip, DETAIL_INVALID_TICKET)
            raise SessionRequiredError("CAS rechazo el ticket")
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
            self._log_failed_login(ip, DETAIL_INVALID_TICKET)
            raise SessionRequiredError("El ticket ya se uso") from None

        # Aprovecha el login, que es poco frecuente, para no acumular filas
        # de sesiones abandonadas sin cerrar.
        self._sessions.purge_expired(now)
        self._audit.log_access(identity.user_id, ip, successful=True)
        logger.info("Sesion abierta para %s", identity.user_id)
        return raw

    def _log_failed_login(self, ip: str, reason: str) -> None:
        self._audit.log_access(None, ip, successful=False, detail=reason)

    def resolve(self, raw: str, now: datetime) -> AuthenticatedUser:
        """Usuario de la sesion de esta cookie, o SessionRequiredError.

        Una sesion vencida -- por vida maxima o por inactividad -- se borra
        en el momento: no hay forma de reactivarla.
        """
        session_hash = hash_secret(raw)
        user_session = self._sessions.get(session_hash)
        if user_session is None:
            raise SessionRequiredError("La sesion no existe")

        if self._is_expired(user_session, now):
            self._sessions.delete(session_hash)
            raise SessionRequiredError("La sesion vencio")

        if now - user_session.last_seen_at > TOUCH_INTERVAL:
            self._sessions.touch(session_hash, now)

        return _to_user(user_session)

    def session_deadline(self, session_id: str, now: datetime) -> datetime | None:
        """Cuando vence la sesion si nadie la usa, o None si ya no vale.

        Es lo que consulta el vigilante de cada WebSocket. A diferencia de
        resolve(), NO cuenta como actividad: si contara, un WebSocket abierto
        mantendria viva la sesion hasta su vida maxima, aunque la persona se
        haya ido. Solo la extiende el uso de REST.

        Una sesion vencida se borra, igual que en resolve().
        """
        user_session = self._sessions.get(session_id)
        if user_session is None:
            return None
        if self._is_expired(user_session, now):
            self._sessions.delete(session_id)
            return None
        return min(user_session.expires_at, user_session.last_seen_at + self._idle_timeout)

    def end_session(self, raw: str) -> str:
        """Borra la sesion de esta cookie, si existe. Idempotente. No audita.

        Es para cuando un login nuevo reemplaza a la sesion que tenia el
        navegador; el logout de la persona es logout().

        Devuelve el id de la sesion (exista o no la fila), para cortar sus
        WebSockets.
        """
        session_id = hash_secret(raw)
        self._sessions.delete(session_id)
        return session_id

    def logout(self, raw: str | None, ip: str) -> str | None:
        """Logout: borra la sesion de esta cookie, si hay, y lo audita.

        Se audita aunque no haya sesion (sin cookie, o ya vencida): el pedido
        de salir existio, y se registra sin usuario.

        Devuelve el id de la sesion, para cortar sus WebSockets, o None si no
        habia cookie.
        """
        session_id = hash_secret(raw) if raw else None
        user_id = self._sessions.delete(session_id) if session_id else None
        self._audit.log_logout(user_id, ip, ACTION_LOGOUT)
        if user_id is not None:
            logger.info("Sesion de %s cerrada por logout", user_id)
        return session_id

    def end_session_by_ticket(self, ticket: str, ip: str) -> str | None:
        """Single Logout: borra la sesion que se abrio con este ticket.

        Solo se audita si se borro una sesion: un aviso por un ticket que no
        es de este sistema, o repetido por CAS, no es un cierre de sesion.
        `ip` es la del servidor de CAS, que es quien manda el aviso.

        Devuelve el id de la sesion borrada, o None si no habia ninguna (ya
        cerrada, vencida, o un ticket que no es de este sistema).
        """
        user_session = self._sessions.delete_by_ticket_hash(hash_secret(ticket))
        if user_session is None:
            return None
        self._audit.log_logout(user_session.user_id, ip, ACTION_SLO)
        logger.info("Sesion de %s cerrada por Single Logout", user_session.user_id)
        return user_session.id

    def _is_expired(self, user_session: UserSession, now: datetime) -> bool:
        return (
            now >= user_session.expires_at
            or now - user_session.last_seen_at > self._idle_timeout
        )


def _to_user(user_session: UserSession) -> AuthenticatedUser:
    return AuthenticatedUser(
        session_id=user_session.id,
        id=user_session.user_id,
        names=user_session.names,
        last_names=user_session.last_names,
        full_name=full_name(user_session.names, user_session.last_names, user_session.cas_user),
    )
