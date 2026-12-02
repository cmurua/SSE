# ORM: refresh tokens emitidos (para poder revocarlos en logout). No hay
# tabla de "usuarios" propia: la identidad la establece CAS de la UNC, y el
# bloqueo por intentos fallidos (RF03) queda a cargo de CAS (ver
# docs/decisions/0003-autenticacion-con-cas.md).
from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    token: Mapped[str] = mapped_column(String, unique=True, index=True)
    subject: Mapped[str] = mapped_column(String, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked: Mapped[bool] = mapped_column(default=False)
