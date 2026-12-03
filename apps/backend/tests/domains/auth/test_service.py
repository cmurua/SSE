# AuthService contra Postgres (ver tests/conftest.py): apertura de la sesion
# con el ticket, resolucion de la cookie y vencimientos. CAS se reemplaza con
# FakeTicketValidator.
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config.settings import Settings, get_settings
from app.core.exceptions import CasUnavailableError, SessionRequiredError
from app.domains.auth.cas import CasIdentity, FakeTicketValidator
from app.domains.auth.models import UserSession
from app.domains.auth.repository import SessionRepository
from app.domains.auth.service import TOUCH_INTERVAL, AuthService, hash_secret

T0 = datetime(2026, 12, 2, 18, 0, tzinfo=UTC)
MAX_HOURS = 12
IDLE_MINUTES = 60

TICKET = "ST-1-abcdef"
JPEREZ = CasIdentity(
    user_id="5f1a2b3c", cas_user="jperez", names="Juan Ignacio", last_names="Perez"
)


@pytest.fixture
def settings() -> Settings:
    return get_settings().model_copy(
        update={"session_max_hours": MAX_HOURS, "session_idle_minutes": IDLE_MINUTES}
    )


def make_service(
    db_session: Session, settings: Settings, tickets: dict | None = None
) -> AuthService:
    validator = FakeTicketValidator(tickets or {})
    return AuthService(validator, SessionRepository(db_session), settings)


def rows(db_session: Session) -> list[UserSession]:
    db_session.expire_all()
    return list(db_session.scalars(select(UserSession)))


def add_session(
    db_session: Session,
    raw: str = "cookie-1",
    *,
    ticket: str = "ST-viejo",
    now: datetime = T0,
    expires_at: datetime = T0 + timedelta(hours=MAX_HOURS),
    names: str | None = "Juan Ignacio",
    last_names: str | None = "Perez",
) -> None:
    SessionRepository(db_session).create(
        session_hash=hash_secret(raw),
        user_id="5f1a2b3c",
        cas_user="jperez",
        names=names,
        last_names=last_names,
        service_ticket_hash=hash_secret(ticket),
        ip_address="10.0.0.1",
        now=now,
        expires_at=expires_at,
    )


# --- login_with_ticket -------------------------------------------------------


async def test_login_crea_la_sesion_y_devuelve_la_cookie(db_session, settings):
    service = make_service(db_session, settings, {TICKET: JPEREZ})

    before = datetime.now(UTC)
    raw = await service.login_with_ticket(TICKET, "10.0.0.7")
    after = datetime.now(UTC)

    [row] = rows(db_session)
    # Ni la cookie ni el ticket quedan en claro.
    assert row.id == hash_secret(raw) != raw
    assert row.service_ticket_hash == hash_secret(TICKET)
    assert row.user_id == "5f1a2b3c"
    assert row.cas_user == "jperez"
    assert row.names == "Juan Ignacio"
    assert row.last_names == "Perez"
    assert row.ip_address == "10.0.0.7"
    assert before <= row.created_at <= after
    assert row.last_seen_at == row.created_at
    assert row.expires_at == row.created_at + timedelta(hours=MAX_HOURS)


async def test_cada_login_genera_una_cookie_distinta_e_imposible_de_adivinar(
    db_session, settings
):
    service = make_service(db_session, settings, {"ST-a": JPEREZ, "ST-b": JPEREZ})

    first = await service.login_with_ticket("ST-a", "10.0.0.7")
    second = await service.login_with_ticket("ST-b", "10.0.0.7")

    assert first != second
    # token_urlsafe(32): 43 caracteres, 256 bits.
    assert len(first) >= 43


async def test_ticket_rechazado_no_crea_sesion(db_session, settings):
    service = make_service(db_session, settings)

    with pytest.raises(SessionRequiredError):
        await service.login_with_ticket("ST-desconocido", "10.0.0.7")

    assert rows(db_session) == []


async def test_ticket_reutilizado_se_rechaza(db_session, settings):
    service = make_service(db_session, settings, {TICKET: JPEREZ})
    await service.login_with_ticket(TICKET, "10.0.0.7")

    with pytest.raises(SessionRequiredError):
        await service.login_with_ticket(TICKET, "10.0.0.7")

    assert len(rows(db_session)) == 1


async def test_si_cas_valida_dos_veces_el_mismo_ticket_la_segunda_se_rechaza(
    db_session, settings
):
    """Defensa propia: no se abren dos sesiones con el mismo ticket."""

    class SiempreValido:
        async def validate(self, ticket: str) -> CasIdentity:
            return JPEREZ

    service = AuthService(SiempreValido(), SessionRepository(db_session), settings)
    await service.login_with_ticket(TICKET, "10.0.0.7")

    with pytest.raises(SessionRequiredError):
        await service.login_with_ticket(TICKET, "10.0.0.7")

    assert len(rows(db_session)) == 1


async def test_cas_caido_no_crea_sesion(db_session, settings):
    service = make_service(db_session, settings, {TICKET: CasUnavailableError("timeout")})

    with pytest.raises(CasUnavailableError):
        await service.login_with_ticket(TICKET, "10.0.0.7")

    assert rows(db_session) == []


async def test_el_login_purga_las_sesiones_vencidas(db_session, settings):
    now = datetime.now(UTC)
    add_session(db_session, "vencida", ticket="ST-v", now=now - timedelta(days=1),
                expires_at=now - timedelta(seconds=1))
    add_session(db_session, "vigente", ticket="ST-w", now=now,
                expires_at=now + timedelta(hours=1))
    service = make_service(db_session, settings, {TICKET: JPEREZ})

    raw = await service.login_with_ticket(TICKET, "10.0.0.7")

    remaining = {row.id for row in rows(db_session)}
    assert remaining == {hash_secret("vigente"), hash_secret(raw)}


# --- resolve -----------------------------------------------------------------


def test_resolve_devuelve_el_usuario_de_la_sesion(db_session, settings):
    add_session(db_session)

    user = make_service(db_session, settings).resolve("cookie-1", T0 + timedelta(minutes=5))

    assert user.session_id == hash_secret("cookie-1")
    assert user.id == "5f1a2b3c"
    assert user.names == "Juan Ignacio"
    assert user.last_names == "Perez"
    assert user.full_name == "Juan Ignacio Perez"


def test_sin_nombres_el_nombre_completo_es_el_usuario_de_cas(db_session, settings):
    add_session(db_session, names=None, last_names=None)

    user = make_service(db_session, settings).resolve("cookie-1", T0)

    assert user.full_name == "jperez"


def test_resolve_de_una_cookie_desconocida_falla(db_session, settings):
    with pytest.raises(SessionRequiredError):
        make_service(db_session, settings).resolve("no-existe", T0)


def test_vencimiento_absoluto(db_session, settings):
    add_session(db_session)
    service = make_service(db_session, settings)
    expires_at = T0 + timedelta(hours=MAX_HOURS)
    # Con actividad reciente, para que lo que corte sea solo la vida maxima.
    SessionRepository(db_session).touch(hash_secret("cookie-1"), expires_at - timedelta(minutes=1))

    service.resolve("cookie-1", expires_at - timedelta(seconds=1))
    with pytest.raises(SessionRequiredError):
        service.resolve("cookie-1", expires_at)

    # Vencida se borra: no hay forma de reactivarla.
    assert rows(db_session) == []


def test_vencimiento_por_inactividad(db_session, settings):
    add_session(db_session)
    service = make_service(db_session, settings)
    idle = timedelta(minutes=IDLE_MINUTES)

    with pytest.raises(SessionRequiredError):
        service.resolve("cookie-1", T0 + idle + timedelta(seconds=1))

    assert rows(db_session) == []


def test_justo_en_el_limite_de_inactividad_sigue_viva(db_session, settings):
    add_session(db_session)

    make_service(db_session, settings).resolve("cookie-1", T0 + timedelta(minutes=IDLE_MINUTES))

    assert len(rows(db_session)) == 1


def test_la_actividad_extiende_la_sesion(db_session, settings):
    add_session(db_session)
    service = make_service(db_session, settings)
    idle = timedelta(minutes=IDLE_MINUTES)

    service.resolve("cookie-1", T0 + idle - timedelta(minutes=1))
    # Sin la actividad de arriba, ya estaria vencida por inactividad.
    service.resolve("cookie-1", T0 + idle + timedelta(minutes=30))


def test_last_seen_at_se_actualiza_a_lo_sumo_una_vez_por_minuto(db_session, settings):
    add_session(db_session)
    service = make_service(db_session, settings)

    service.resolve("cookie-1", T0 + TOUCH_INTERVAL)
    [row] = rows(db_session)
    assert row.last_seen_at == T0

    later = T0 + TOUCH_INTERVAL + timedelta(seconds=1)
    service.resolve("cookie-1", later)
    [row] = rows(db_session)
    assert row.last_seen_at == later


# --- end_session -------------------------------------------------------------


def test_end_session_borra_la_sesion_y_es_idempotente(db_session, settings):
    add_session(db_session)
    service = make_service(db_session, settings)

    first = service.end_session("cookie-1")
    second = service.end_session("cookie-1")

    assert rows(db_session) == []
    # El id sale igual aunque la fila ya no exista: con el se cortan los
    # WebSockets que hayan quedado abiertos.
    assert first == second == hash_secret("cookie-1")


# --- end_session_by_ticket (Single Logout) -----------------------------------


def test_single_logout_borra_solo_la_sesion_abierta_con_ese_ticket(db_session, settings):
    add_session(db_session, "cookie-1", ticket="ST-1")
    add_session(db_session, "cookie-2", ticket="ST-2")
    service = make_service(db_session, settings)

    session_id = service.end_session_by_ticket("ST-1")

    assert session_id == hash_secret("cookie-1")
    assert [row.id for row in rows(db_session)] == [hash_secret("cookie-2")]


def test_single_logout_de_un_ticket_sin_sesion_no_borra_nada(db_session, settings):
    add_session(db_session, ticket="ST-1")
    service = make_service(db_session, settings)

    assert service.end_session_by_ticket("ST-desconocido") is None
    assert len(rows(db_session)) == 1


# --- session_deadline (vigilante de los WebSocket) ---------------------------


def test_el_vencimiento_es_el_de_la_inactividad_si_llega_antes(db_session, settings):
    add_session(db_session)
    service = make_service(db_session, settings)

    deadline = service.session_deadline(hash_secret("cookie-1"), T0 + timedelta(minutes=5))

    assert deadline == T0 + timedelta(minutes=IDLE_MINUTES)


def test_el_vencimiento_es_el_absoluto_si_llega_antes(db_session, settings):
    add_session(db_session, expires_at=T0 + timedelta(minutes=10))
    service = make_service(db_session, settings)

    deadline = service.session_deadline(hash_secret("cookie-1"), T0 + timedelta(minutes=5))

    assert deadline == T0 + timedelta(minutes=10)


def test_consultar_el_vencimiento_no_cuenta_como_actividad(db_session, settings):
    """Lo consulta el vigilante de cada WebSocket: si contara, una pestana
    abierta mantendria viva la sesion de alguien que se fue."""
    add_session(db_session)
    service = make_service(db_session, settings)

    service.session_deadline(hash_secret("cookie-1"), T0 + timedelta(minutes=30))

    [row] = rows(db_session)
    assert row.last_seen_at == T0


def test_el_vencimiento_sigue_a_la_actividad_rest(db_session, settings):
    """El vigilante vuelve a consultar al despertar porque REST pudo haber
    corrido el vencimiento."""
    add_session(db_session)
    service = make_service(db_session, settings)
    activity = T0 + timedelta(minutes=30)

    service.resolve("cookie-1", activity)

    deadline = service.session_deadline(hash_secret("cookie-1"), activity)
    assert deadline == activity + timedelta(minutes=IDLE_MINUTES)


@pytest.mark.parametrize(
    ("expires_at", "now"),
    [
        (T0 + timedelta(hours=MAX_HOURS), T0 + timedelta(minutes=IDLE_MINUTES, seconds=1)),
        (T0 + timedelta(minutes=10), T0 + timedelta(minutes=10)),
    ],
    ids=["inactividad", "absoluto"],
)
def test_una_sesion_vencida_no_tiene_vencimiento_y_se_borra(
    db_session, settings, expires_at, now
):
    add_session(db_session, expires_at=expires_at)
    service = make_service(db_session, settings)

    assert service.session_deadline(hash_secret("cookie-1"), now) is None
    assert rows(db_session) == []


def test_una_sesion_cerrada_no_tiene_vencimiento(db_session, settings):
    service = make_service(db_session, settings)

    assert service.session_deadline(hash_secret("cookie-1"), T0) is None
