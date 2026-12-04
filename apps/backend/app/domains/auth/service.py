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
#
# Inactividad (ADR 0007): `last_seen_at` es la ultima actividad del usuario,
# y solo la actualiza POST /auth/activity (record_activity()). Las requests
# REST y los WebSocket no la extienden: el SPA los hace solo, sin nadie
# delante. Una sesion inactiva se cierra como un logout, con `detail = idle`.
from __future__ import annotations

import hashlib
import logging
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import anyio
from sqlalchemy.exc import IntegrityError

from app.config.settings import Settings
from app.core.exceptions import (
    CasUnavailableError,
    SessionIdleError,
    SessionRequiredError,
)
from app.domains.audit.service import (
    ACTION_LOGOUT,
    ACTION_SLO,
    DETAIL_CAS_UNAVAILABLE,
    DETAIL_IDLE,
    DETAIL_INVALID_TICKET,
    AuditService,
)
from app.domains.auth.cas import CasIdentity, TicketValidator
from app.domains.auth.cas.schemas import full_name
from app.domains.auth.models import UserSession
from app.domains.auth.repository import SessionRepository
from app.domains.auth.schemas import AuthenticatedUser

logger = logging.getLogger(__name__)

# Un aviso de actividad a menos de esto del ultimo que se guardo se descarta
# sin error. Es un tope contra un cliente que lo mande en loop, no parte del
# ritmo normal: el SPA lo manda como mucho una vez por minuto. Es la mitad de
# esa ventana a proposito: con el mismo valor, el envio del final de la
# ventana quedaria justo en el limite y podria descartarse (ADR 0007).
ACTIVITY_MIN_INTERVAL = timedelta(seconds=30)

# 32 bytes aleatorios: imposible de adivinar, como el id de express-session.
_SESSION_TOKEN_BYTES = 32


def hash_secret(value: str) -> str:
    """sha256 en hexadecimal: como se guardan la cookie y el ticket."""
    return hashlib.sha256(value.encode()).hexdigest()


@dataclass(frozen=True)
class SessionDeadline:
    """Proximo vencimiento de una sesion, si nadie la usa.

    `idle` dice cual de los dos es: True si vence por inactividad, False si
    por su vida maxima. El vigilante de los WebSocket lo necesita para elegir
    el motivo del cierre cuando, al despertar, la sesion ya no esta.
    """

    at: datetime
    idle: bool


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

    def resolve(self, raw: str, now: datetime, ip: str) -> AuthenticatedUser:
        """Usuario de la sesion de esta cookie.

        No cuenta como actividad: eso es record_activity().

        - No existe o vencio su vida maxima: SessionRequiredError.
        - Vencio por inactividad: SessionIdleError, y queda en la auditoria
          como un logout con `detail = idle`, con `ip`.

        Una sesion vencida se borra en el momento: no hay forma de
        reactivarla.
        """
        return _to_user(self._alive_session(hash_secret(raw), now, ip))

    def session_deadline(self, session_id: str, now: datetime, ip: str) -> SessionDeadline:
        """Cuando vence la sesion si nadie la usa.

        Es lo que consulta el vigilante de cada WebSocket. Como resolve(), no
        cuenta como actividad: si contara, un WebSocket abierto mantendria
        viva la sesion hasta su vida maxima, aunque la persona se haya ido.
        Solo la extiende POST /auth/activity.

        Si la sesion ya no vale, lanza y la borra igual que resolve(): con
        SessionIdleError si fue por inactividad.
        """
        user_session = self._alive_session(session_id, now, ip)
        idle_at = user_session.last_seen_at + self._idle_timeout
        if idle_at < user_session.expires_at:
            return SessionDeadline(at=idle_at, idle=True)
        return SessionDeadline(at=user_session.expires_at, idle=False)

    def record_activity(self, session_id: str, now: datetime) -> bool:
        """Actividad del usuario (POST /auth/activity): corre la inactividad.

        Un aviso a menos de ACTIVITY_MIN_INTERVAL del ultimo que se guardo se
        descarta. Devuelve si se guardo. No valida la sesion: eso lo hace
        antes resolve(), que es la que la da por inactiva.
        """
        return self._sessions.touch(
            session_id, now, seen_before=now - ACTIVITY_MIN_INTERVAL
        )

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

    def logout(self, raw: str | None, ip: str, *, idle: bool = False) -> str | None:
        """Logout: borra la sesion de esta cookie, si hay, y lo audita.

        Se audita aunque no haya sesion (sin cookie, o ya vencida): el pedido
        de salir existio, y se registra sin usuario. Con `idle` es el cierre
        por inactividad que hace el navegador, y queda con `detail = idle`.
        Si fue el servidor el que la dio por inactiva, la sesion ya no esta y
        la fila con el usuario la escribio _alive_session().

        Devuelve el id de la sesion, para cortar sus WebSockets, o None si no
        habia cookie.
        """
        session_id = hash_secret(raw) if raw else None
        user_id = self._sessions.delete(session_id) if session_id else None
        self._audit.log_logout(user_id, ip, ACTION_LOGOUT, DETAIL_IDLE if idle else None)
        if user_id is not None:
            logger.info(
                "Sesion de %s cerrada por logout%s", user_id, " (inactividad)" if idle else ""
            )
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

    def _alive_session(self, session_id: str, now: datetime, ip: str) -> UserSession:
        """La sesion, si sigue valiendo. Si no, la borra y lanza.

        La vida maxima se mira primero: pasadas las 12 h la sesion vence
        aunque tambien este inactiva, y ese es el vencimiento comun, no un
        cierre por inactividad (ADR 0007).

        Justo en el limite de inactividad todavia vale.
        """
        user_session = self._sessions.get(session_id)
        if user_session is None:
            raise SessionRequiredError("La sesion no existe")

        if now >= user_session.expires_at:
            self._sessions.delete(session_id)
            raise SessionRequiredError("La sesion vencio")

        if now - user_session.last_seen_at > self._idle_timeout:
            # Se audita solo si este pedido fue el que la borro: dos que la
            # encuentran inactiva a la vez (dos pestanas, o REST y un
            # vigilante) no dejan dos filas.
            user_id = self._sessions.delete(session_id)
            if user_id is not None:
                self._audit.log_logout(user_id, ip, ACTION_LOGOUT, DETAIL_IDLE)
                logger.info("Sesion de %s cerrada por inactividad", user_id)
            raise SessionIdleError("La sesion vencio por inactividad")

        return user_session


def _to_user(user_session: UserSession) -> AuthenticatedUser:
    return AuthenticatedUser(
        session_id=user_session.id,
        id=user_session.user_id,
        names=user_session.names,
        last_names=user_session.last_names,
        full_name=full_name(user_session.names, user_session.last_names, user_session.cas_user),
    )
