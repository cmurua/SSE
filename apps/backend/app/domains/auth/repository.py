# Persistencia de las sesiones de servidor (`user_sessions`).
#
# El repositorio solo trabaja con hashes: el valor de la cookie y el service
# ticket los hashea quien lo llama (AuthService), asi que nunca pasan por aca
# en claro. Las reglas de vencimiento (inactividad, cuando actualizar
# `last_seen_at`) tambien son del servicio; aca solo se guardan y se borran
# filas.
#
# Cada escritura hace commit en el momento: un logout o un Single Logout
# tienen que quedar firmes aunque lo que viene despues en el request falle.
from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domains.auth.models import UserSession


class SessionRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def create(
        self,
        *,
        session_hash: str,
        user_id: str,
        cas_user: str,
        names: str | None,
        last_names: str | None,
        service_ticket_hash: str,
        ip_address: str,
        now: datetime,
        expires_at: datetime,
    ) -> UserSession:
        """Guarda una sesion nueva, con `created_at` y `last_seen_at` en `now`.

        Un `service_ticket_hash` o un `session_hash` repetido lanza
        IntegrityError. Antes se deshace la transaccion, para que el llamador
        pueda seguir usando la misma sesion de SQLAlchemy (p. ej. para
        auditar el fallo).
        """
        user_session = UserSession(
            id=session_hash,
            user_id=user_id,
            cas_user=cas_user,
            names=names,
            last_names=last_names,
            service_ticket_hash=service_ticket_hash,
            ip_address=ip_address,
            created_at=now,
            last_seen_at=now,
            expires_at=expires_at,
        )
        self._db.add(user_session)
        try:
            self._db.commit()
        except IntegrityError:
            self._db.rollback()
            raise
        return user_session

    def get(self, session_hash: str) -> UserSession | None:
        """La sesion, este vencida o no: decidirlo es del servicio."""
        return self._db.get(UserSession, session_hash)

    def touch(
        self, session_hash: str, now: datetime, *, seen_before: datetime | None = None
    ) -> bool:
        """Registra actividad. Devuelve si se guardo.

        Con `seen_before`, solo se guarda si `last_seen_at <= seen_before`:
        es el tope de POST /auth/activity, en la misma sentencia para que dos
        avisos simultaneos no lo salteen. False si la sesion ya no existe o
        si se descarto por ese tope.
        """
        condition = UserSession.id == session_hash
        if seen_before is not None:
            condition = condition & (UserSession.last_seen_at <= seen_before)
        result = self._db.execute(
            update(UserSession)
            .where(condition)
            .values(last_seen_at=now)
            # La sesion de SQLAlchemy puede tener la fila cargada: se le
            # actualiza el valor para que un get() posterior no lo vea viejo.
            .execution_options(synchronize_session="fetch")
        )
        self._db.commit()
        return result.rowcount > 0

    def delete(self, session_hash: str) -> str | None:
        """Borra la sesion y devuelve su `user_id` (para la auditoria del logout).

        None si no existia: el logout es idempotente. Lee y borra en la misma
        sentencia (RETURNING), asi no hay ventana entre las dos.
        """
        user_id = self._db.scalar(
            delete(UserSession)
            .where(UserSession.id == session_hash)
            .returning(UserSession.user_id)
        )
        self._db.commit()
        return user_id

    def delete_by_ticket_hash(self, ticket_hash: str) -> UserSession | None:
        """Borra la sesion creada con ese ticket (Single Logout) y la devuelve.

        Se devuelve la fila para que el llamador sepa que sesion cerro (p. ej.
        para cortar sus WebSockets). Ya borrada, queda desvinculada de la
        sesion de SQLAlchemy con sus atributos cargados.
        """
        user_session = self._db.scalar(
            select(UserSession).where(UserSession.service_ticket_hash == ticket_hash)
        )
        if user_session is None:
            return None
        self._db.delete(user_session)
        self._db.commit()
        return user_session

    def purge_expired(self, now: datetime) -> int:
        """Borra las sesiones con vencimiento absoluto alcanzado (`expires_at <= now`).

        No mira la inactividad: esa la controla el servicio al resolver cada
        sesion, que es donde se conoce el limite configurado.
        Devuelve cuantas borro.
        """
        result = self._db.execute(
            delete(UserSession).where(UserSession.expires_at <= now)
        )
        self._db.commit()
        return result.rowcount
