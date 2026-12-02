# ORM: sesiones de servidor del login con CAS (ver
# docs/decisions/0003-autenticacion-con-cas.md y
# docs/architecture/data-model.md). No hay tabla de "usuarios" propia: la
# identidad la establece CAS de la UNC, y el bloqueo por intentos fallidos
# (RF03) queda a cargo de CAS.
from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

# Largo de un sha256 en hexadecimal.
SHA256_HEX_LENGTH = 64


class UserSession(Base):
    """Una sesion abierta. Logout, Single Logout y el vencimiento la borran.

    Ni la cookie ni el service ticket se guardan en claro, solo su sha256: si
    la base se filtra, no sirve para suplantar a nadie ni para disparar un
    Single Logout ajeno.
    """

    __tablename__ = "user_sessions"

    # sha256 (hex) del valor de la cookie de sesion.
    id: Mapped[str] = mapped_column(String(SHA256_HEX_LENGTH), primary_key=True)
    # `_id` de CAS.
    user_id: Mapped[str] = mapped_column(String, index=True)
    # El `user` de CAS (el principal).
    cas_user: Mapped[str] = mapped_column(String)
    names: Mapped[str | None] = mapped_column(String, nullable=True)
    last_names: Mapped[str | None] = mapped_column(String, nullable=True)
    # sha256 del service ticket con el que se creo la sesion: es la clave con
    # la que CAS pide el Single Logout.
    service_ticket_hash: Mapped[str] = mapped_column(
        String(SHA256_HEX_LENGTH), unique=True, index=True
    )
    ip_address: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Ultima actividad: base del vencimiento por inactividad.
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Vencimiento absoluto. Indexado para la purga de vencidas.
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
