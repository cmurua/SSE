# OperationLifecycleRepository contra Postgres (ver tests/conftest.py).
from datetime import UTC, datetime

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domains.historicals.models import Operation
from app.domains.reactor_state.repository import (
    OperationLifecycleRepository,
    next_operation_id,
)


def _repository(db_session: Session) -> OperationLifecycleRepository:
    # El repositorio abre y cierra su propia sesion en cada llamada: se le da
    # una nueva sobre la misma conexion, asi ve los datos del test y el
    # rollback del final los borra igual.
    connection = db_session.connection()
    return OperationLifecycleRepository(
        lambda: Session(bind=connection, join_transaction_mode="create_savepoint")
    )


def _operation(operation_id: str, started_at: datetime, ended_at: datetime | None) -> Operation:
    return Operation(
        id=operation_id,
        name=operation_id,
        started_at=started_at,
        ended_at=ended_at,
        operator="Desconocido",
        notes=None,
    )


def test_last_ended_at_sin_operaciones_es_none(db_session: Session):
    assert _repository(db_session).last_ended_at() is None


def test_last_ended_at_es_el_cierre_mas_reciente_e_ignora_la_abierta(db_session: Session):
    db_session.add_all(
        [
            _operation(
                "OP-2026-001",
                datetime(2026, 11, 18, 20, 0, tzinfo=UTC),
                datetime(2026, 11, 18, 20, 30, tzinfo=UTC),
            ),
            _operation(
                "OP-2026-002",
                datetime(2026, 11, 18, 21, 0, tzinfo=UTC),
                datetime(2026, 11, 18, 22, 56, 9, tzinfo=UTC),
            ),
            _operation("OP-2026-003", datetime(2026, 11, 18, 23, 0, tzinfo=UTC), None),
        ]
    )
    db_session.flush()

    assert _repository(db_session).last_ended_at() == datetime(
        2026, 11, 18, 22, 56, 9, tzinfo=UTC
    )


def test_el_id_lleva_el_anio_del_calendario_del_reactor(db_session: Session):
    # 31/12 a las 22:00 en Cordoba es 01:00 UTC del 1/1: el ID tiene que ser
    # del anio que ve el usuario, el mismo del nombre por defecto.
    when = datetime(2027, 1, 1, 1, 0, tzinfo=UTC)
    assert next_operation_id(db_session, when) == "OP-2026-001"

    db_session.add(_operation("OP-2026-007", datetime(2026, 5, 1, tzinfo=UTC), None))
    db_session.flush()
    assert next_operation_id(db_session, when) == "OP-2026-008"
    assert next_operation_id(db_session, datetime(2027, 1, 1, 4, 0, tzinfo=UTC)) == "OP-2027-001"


def test_close_open_nunca_cierra_antes_del_inicio(db_session: Session):
    inicio = datetime(2030, 6, 1, tzinfo=UTC)
    db_session.add(_operation("OP-2030-001", inicio, None))
    db_session.flush()

    closed = _repository(db_session).close_open(datetime(2026, 12, 4, tzinfo=UTC))

    assert closed["ended_at"] == inicio


def test_la_base_rechaza_un_cierre_anterior_al_inicio(db_session: Session):
    db_session.add(
        _operation(
            "OP-2026-001",
            datetime(2026, 12, 4, 12, 0, tzinfo=UTC),
            datetime(2026, 12, 4, 11, 0, tzinfo=UTC),
        )
    )
    with pytest.raises(IntegrityError, match="ck_operations_cierre_posterior_al_inicio"):
        db_session.flush()
