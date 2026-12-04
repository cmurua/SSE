# AuditService contra Postgres (ver tests/conftest.py): los eventos de acceso
# del CU01 y que una falla de escritura no bloquee el login ni el logout.
#
# El registro de exportaciones se prueba desde su endpoint, en
# tests/domains/exports/test_router.py.
from datetime import UTC, datetime

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domains.audit.models import AuditLog
from app.domains.audit.repository import AuditRepository
from app.domains.audit.service import AuditService


@pytest.fixture
def service(db_session: Session) -> AuditService:
    return AuditService(AuditRepository(db_session))


def entries(db_session: Session) -> list[AuditLog]:
    db_session.expire_all()
    return list(db_session.scalars(select(AuditLog).order_by(AuditLog.id)))


def test_login_exitoso(service: AuditService, db_session: Session):
    before = datetime.now(UTC)
    service.log_access("5f1a2b3c", "10.0.0.7", successful=True)
    after = datetime.now(UTC)

    [entry] = entries(db_session)
    assert entry.user == "5f1a2b3c"
    assert entry.ip_address == "10.0.0.7"
    assert entry.action == "login"
    assert entry.result == "success"
    assert entry.detail is None
    assert before <= entry.created_at <= after


@pytest.mark.parametrize("reason", ["invalid_ticket", "cas_unavailable"])
def test_login_fallido_sin_usuario_y_con_el_motivo(
    service: AuditService, db_session: Session, reason: str
):
    service.log_access(None, "10.0.0.7", successful=False, detail=reason)

    [entry] = entries(db_session)
    assert entry.user is None
    assert entry.action == "login"
    assert entry.result == "failure"
    assert entry.detail == reason


@pytest.mark.parametrize("action", ["logout", "slo"])
def test_cierre_de_sesion(service: AuditService, db_session: Session, action: str):
    service.log_logout("5f1a2b3c", "10.0.0.9", action)

    [entry] = entries(db_session)
    assert (entry.user, entry.ip_address, entry.action, entry.result, entry.detail) == (
        "5f1a2b3c", "10.0.0.9", action, "success", None,
    )
    assert entry.created_at is not None


def test_cierre_por_inactividad_con_el_motivo(service: AuditService, db_session: Session):
    service.log_logout("5f1a2b3c", "10.0.0.9", "logout", detail="idle")

    [entry] = entries(db_session)
    assert (entry.user, entry.action, entry.detail) == ("5f1a2b3c", "logout", "idle")


def test_logout_sin_sesion_se_registra_sin_usuario(service: AuditService, db_session: Session):
    service.log_logout(None, "10.0.0.7", "logout")

    [entry] = entries(db_session)
    assert entry.user is None


def test_si_falla_la_escritura_no_lanza_y_queda_en_el_log(
    service: AuditService, db_session: Session, caplog
):
    # Una falla real de la base: la IP no admite NULL.
    service.log_access("5f1a2b3c", None, successful=True)  # type: ignore[arg-type]

    [record] = [r for r in caplog.records if r.levelname == "ERROR"]
    assert record.getMessage() == (
        "No se pudo registrar en la auditoria: login (success) de 5f1a2b3c"
    )
    assert record.exc_info is not None


def test_despues_de_una_falla_la_sesion_de_base_sigue_sirviendo(
    service: AuditService, db_session: Session
):
    """La sesion de SQLAlchemy es la misma del login: si quedara a medio
    deshacer, el resto del request fallaria."""
    service.log_logout("5f1a2b3c", None, "logout")  # type: ignore[arg-type]

    assert db_session.scalar(text("select 1")) == 1
    service.log_logout("5f1a2b3c", "10.0.0.7", "logout")
    assert [entry.ip_address for entry in entries(db_session)] == ["10.0.0.7"]


def test_una_exportacion_sin_constancia_si_propaga_el_error(service: AuditService):
    """A diferencia de los accesos: el CSV no se entrega si no quedo registrado."""
    with pytest.raises(IntegrityError):
        service.log_export("5f1a2b3c", None, {"format": "csv"})  # type: ignore[arg-type]
