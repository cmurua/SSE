# Servicio transversal usado por el resto de los dominios para dejar
# trazabilidad (RNF03): accesos, errores, exportaciones, consultas y
# conexiones WebSocket. No expone router propio (no es un modulo con UI).
#
# Hoy estan implementados los accesos (login, logout y Single Logout, tarea
# 1.10) y las exportaciones (tarea 5.8); el resto espera a la tarea que lo
# use.
#
# Nunca se guardan tickets, valores de cookie ni ids de sesion: con un ticket
# vigente o una cookie se podria suplantar a alguien, y el id de sesion es el
# sha256 de la cookie.
from __future__ import annotations

import json
import logging
from typing import Any, Final, Literal

from sqlalchemy.exc import SQLAlchemyError

from app.domains.audit.repository import AuditRepository

logger = logging.getLogger(__name__)

# Final: asi el tipo es el literal y no `str`, y ACTION_LOGOUT y ACTION_SLO
# se pueden pasar donde se espera un LogoutAction.
ACTION_LOGIN: Final = "login"
ACTION_LOGOUT: Final = "logout"
# Cierre de sesion avisado por CAS (Single Logout).
ACTION_SLO: Final = "slo"
ACTION_EXPORT = "export"

RESULT_SUCCESS = "success"
RESULT_FAILURE = "failure"

# Motivos de un login fallido, en `detail`. Las contrasenas incorrectas
# ocurren en CAS: el SSE nunca las ve.
DETAIL_INVALID_TICKET = "invalid_ticket"
DETAIL_CAS_UNAVAILABLE = "cas_unavailable"
# Motivo de un logout por inactividad (ADR 0007): lo escribe AuthService al
# detectarla, y el logout con `reason=idle` que hace despues el navegador.
DETAIL_IDLE = "idle"

LogoutAction = Literal["logout", "slo"]


class AuditService:
    def __init__(self, audit_repository: AuditRepository) -> None:
        self._audit_repository = audit_repository

    def log_access(
        self, user: str | None, ip: str, successful: bool, detail: str | None = None
    ) -> None:
        """Deja constancia de un intento de login.

        En un fallo, `user` es None (CAS no confirmo a nadie) y `detail` el
        motivo: DETAIL_INVALID_TICKET o DETAIL_CAS_UNAVAILABLE.

        No lanza: si no se puede escribir, lo loguea y el login sigue.
        """
        self._record_access(
            user=user,
            ip=ip,
            action=ACTION_LOGIN,
            result=RESULT_SUCCESS if successful else RESULT_FAILURE,
            detail=detail,
        )

    def log_logout(
        self, user: str | None, ip: str, action: LogoutAction, detail: str | None = None
    ) -> None:
        """Deja constancia de un cierre de sesion: `logout` o `slo`.

        `user` es None si no habia sesion que cerrar (p. ej. un logout con la
        sesion ya vencida). `detail` es el motivo, si lo hay: DETAIL_IDLE.
        No lanza, como log_access().
        """
        self._record_access(
            user=user, ip=ip, action=action, result=RESULT_SUCCESS, detail=detail
        )

    def log_error(self, user: str | None, ip: str, detail: str) -> None:
        raise NotImplementedError

    def log_export(self, user: str, ip: str, detail: dict[str, Any]) -> None:
        """Deja constancia de una exportacion (PNG o CSV).

        `detail` se guarda como JSON (formato, operacion, variables, ventana,
        archivo) para poder filtrarlo despues sin parsear texto libre.

        A diferencia de los accesos, si falla la escritura el error se
        propaga: una exportacion sin constancia no se entrega.
        """
        self._audit_repository.add(
            user=user,
            ip_address=ip,
            action=ACTION_EXPORT,
            result=RESULT_SUCCESS,
            detail=json.dumps(detail, ensure_ascii=False, sort_keys=True),
        )

    def log_query(self, user: str, ip: str, detail: str) -> None:
        raise NotImplementedError

    def log_ws_connection(self, user: str, ip: str, topic: str, connected: bool) -> None:
        raise NotImplementedError

    def _record_access(
        self, *, user: str | None, ip: str, action: str, result: str, detail: str | None
    ) -> None:
        """Escribe un evento de acceso sin bloquear a quien lo llama.

        Que la base de auditoria falle no puede dejar a alguien sin entrar o
        sin salir: el error queda en el log de la aplicacion.
        """
        try:
            self._audit_repository.add(
                user=user, ip_address=ip, action=action, result=result, detail=detail
            )
        except SQLAlchemyError:
            logger.exception(
                "No se pudo registrar en la auditoria: %s (%s) de %s", action, result, user
            )
