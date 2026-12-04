# SessionRepository contra Postgres (ver tests/conftest.py).
import hashlib
from datetime import UTC, datetime, timedelta, timezone

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domains.auth.models import UserSession
from app.domains.auth.repository import SessionRepository

NOW = datetime(2026, 12, 2, 18, 0, tzinfo=UTC)


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _create(
    repository: SessionRepository,
    cookie: str = "cookie-1",
    ticket: str = "ST-1",
    *,
    now: datetime = NOW,
    expires_at: datetime = NOW + timedelta(hours=12),
) -> UserSession:
    return repository.create(
        session_hash=_sha256(cookie),
        user_id="5f1a2b3c",
        cas_user="jperez",
        names="Juan",
        last_names="Perez",
        service_ticket_hash=_sha256(ticket),
        ip_address="10.0.0.1",
        now=now,
        expires_at=expires_at,
    )


def test_crear_y_buscar_por_hash(db_session: Session):
    repository = SessionRepository(db_session)
    _create(repository)
    db_session.expire_all()

    found = repository.get(_sha256("cookie-1"))

    assert found is not None
    assert found.user_id == "5f1a2b3c"
    assert found.cas_user == "jperez"
    assert found.names == "Juan"
    assert found.last_names == "Perez"
    assert found.service_ticket_hash == _sha256("ST-1")
    assert found.ip_address == "10.0.0.1"
    assert found.created_at == NOW
    assert found.last_seen_at == NOW
    assert found.expires_at == NOW + timedelta(hours=12)


def test_buscar_una_sesion_inexistente_es_none(db_session: Session):
    assert SessionRepository(db_session).get(_sha256("no-existe")) is None


def test_la_fila_no_guarda_la_cookie_ni_el_ticket_en_claro(db_session: Session):
    repository = SessionRepository(db_session)
    _create(repository, cookie="valor-secreto-de-la-cookie", ticket="ST-ticket-secreto")
    db_session.expire_all()

    row = repository.get(_sha256("valor-secreto-de-la-cookie"))

    assert row is not None
    stored = [getattr(row, column.key) for column in UserSession.__table__.columns]
    assert not any("valor-secreto-de-la-cookie" in str(value) for value in stored)
    assert not any("ST-ticket-secreto" in str(value) for value in stored)


def test_touch_actualiza_last_seen_at(db_session: Session):
    repository = SessionRepository(db_session)
    _create(repository)
    later = NOW + timedelta(minutes=5)

    assert repository.touch(_sha256("cookie-1"), later) is True
    db_session.expire_all()

    found = repository.get(_sha256("cookie-1"))
    assert found is not None
    assert found.last_seen_at == later
    assert found.created_at == NOW


def test_un_ticket_repetido_falla_y_deja_la_sesion_usable(db_session: Session):
    repository = SessionRepository(db_session)
    _create(repository, cookie="cookie-1", ticket="ST-1")

    # Dos sesiones con el mismo ticket harian ambiguo el Single Logout.
    with pytest.raises(IntegrityError):
        _create(repository, cookie="cookie-2", ticket="ST-1")

    # Despues del error se puede seguir usando la sesion (p. ej. para auditar).
    assert repository.get(_sha256("cookie-1")) is not None
    assert repository.get(_sha256("cookie-2")) is None


def test_una_cookie_repetida_falla_y_deja_la_sesion_usable(db_session: Session):
    repository = SessionRepository(db_session)
    _create(repository, cookie="cookie-1", ticket="ST-1")

    with pytest.raises(IntegrityError):
        _create(repository, cookie="cookie-1", ticket="ST-2")

    found = repository.get(_sha256("cookie-1"))
    assert found is not None
    assert found.service_ticket_hash == _sha256("ST-1")


def test_touch_se_ve_en_la_sesion_ya_cargada(db_session: Session):
    repository = SessionRepository(db_session)
    loaded = _create(repository)
    later = NOW + timedelta(minutes=5)

    repository.touch(_sha256("cookie-1"), later)

    # Sin expire_all: el objeto que ya estaba en memoria tiene que actualizarse.
    assert loaded.last_seen_at == later


def test_touch_de_una_sesion_inexistente_devuelve_false(db_session: Session):
    assert SessionRepository(db_session).touch(_sha256("no-existe"), NOW) is False


def test_touch_con_seen_before_solo_guarda_si_la_actividad_es_anterior(db_session: Session):
    """El tope de POST /auth/activity, en la misma sentencia que el UPDATE."""
    repository = SessionRepository(db_session)
    _create(repository)
    later = NOW + timedelta(seconds=40)
    session_hash = _sha256("cookie-1")

    assert repository.touch(session_hash, later, seen_before=NOW - timedelta(seconds=1)) is False
    assert repository.touch(session_hash, later, seen_before=NOW) is True
    db_session.expire_all()

    found = repository.get(_sha256("cookie-1"))
    assert found is not None
    assert found.last_seen_at == later


def test_borrar_la_sesion_devuelve_su_usuario(db_session: Session):
    repository = SessionRepository(db_session)
    _create(repository)
    _create(repository, cookie="cookie-2", ticket="ST-2")

    # Lo necesita la auditoria del logout.
    assert repository.delete(_sha256("cookie-1")) == "5f1a2b3c"

    assert repository.get(_sha256("cookie-1")) is None
    assert repository.get(_sha256("cookie-2")) is not None


def test_borrar_una_sesion_inexistente_devuelve_none(db_session: Session):
    assert SessionRepository(db_session).delete(_sha256("no-existe")) is None


def test_borrar_por_ticket_devuelve_la_sesion_borrada(db_session: Session):
    repository = SessionRepository(db_session)
    _create(repository)
    _create(repository, cookie="cookie-2", ticket="ST-2")

    deleted = repository.delete_by_ticket_hash(_sha256("ST-1"))

    # El llamador necesita saber que sesion cerro, aun despues del commit.
    assert deleted is not None
    assert deleted.id == _sha256("cookie-1")
    assert deleted.user_id == "5f1a2b3c"
    assert repository.get(_sha256("cookie-1")) is None
    assert repository.get(_sha256("cookie-2")) is not None


def test_borrar_dos_veces_por_el_mismo_ticket(db_session: Session):
    # CAS puede reintentar el POST de Single Logout.
    repository = SessionRepository(db_session)
    _create(repository)

    assert repository.delete_by_ticket_hash(_sha256("ST-1")) is not None
    assert repository.delete_by_ticket_hash(_sha256("ST-1")) is None


def test_borrar_por_un_ticket_desconocido_es_none(db_session: Session):
    repository = SessionRepository(db_session)
    _create(repository)

    assert repository.delete_by_ticket_hash(_sha256("ST-otro")) is None
    assert repository.get(_sha256("cookie-1")) is not None


def test_purgar_borra_solo_las_vencidas(db_session: Session):
    repository = SessionRepository(db_session)
    _create(repository, "vencida", "ST-1", expires_at=NOW - timedelta(minutes=1))
    _create(repository, "vence-justo-ahora", "ST-2", expires_at=NOW)
    _create(repository, "vigente", "ST-3", expires_at=NOW + timedelta(minutes=1))

    assert repository.purge_expired(NOW) == 2

    db_session.expire_all()
    assert repository.get(_sha256("vencida")) is None
    assert repository.get(_sha256("vence-justo-ahora")) is None
    assert repository.get(_sha256("vigente")) is not None


def test_purgar_no_mira_la_inactividad(db_session: Session):
    # La inactividad la controla el servicio: una sesion sin actividad hace
    # horas, pero con vencimiento absoluto futuro, no se purga aca.
    repository = SessionRepository(db_session)
    _create(
        repository, now=NOW - timedelta(hours=11), expires_at=NOW + timedelta(hours=1)
    )

    assert repository.purge_expired(NOW) == 0
    assert repository.get(_sha256("cookie-1")) is not None


def test_purgar_con_otra_zona_horaria(db_session: Session):
    # Las fechas se comparan como instantes, no como horas de reloj.
    argentina = timezone(timedelta(hours=-3))
    repository = SessionRepository(db_session)
    _create(repository, expires_at=(NOW + timedelta(hours=1)).astimezone(argentina))

    assert repository.purge_expired(NOW + timedelta(minutes=59)) == 0
    assert repository.purge_expired(NOW + timedelta(hours=1)) == 1


def test_purgar_sin_vencidas_no_borra_nada(db_session: Session):
    repository = SessionRepository(db_session)
    _create(repository)

    assert repository.purge_expired(NOW) == 0
    assert repository.get(_sha256("cookie-1")) is not None
