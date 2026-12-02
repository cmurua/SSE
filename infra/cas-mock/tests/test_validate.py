# /p3/proxyValidate y /p3/serviceValidate: el XML CAS 3.0, que cada ticket
# sirva una sola vez, el vencimiento y el chequeo del service.
import pytest
from fastapi.testclient import TestClient

from tests.conftest import ManualClock
from tests.helpers import CAS_NS, SERVICE, failure_code, login, ticket_from, validate


def _attribute(root, name: str) -> str | None:
    element = root.find(f"cas:authenticationSuccess/cas:attributes/cas:{name}", CAS_NS)
    return None if element is None else element.text


@pytest.mark.parametrize("path", ["proxyValidate", "serviceValidate"])
def test_un_ticket_valido_devuelve_la_identidad(client: TestClient, path: str) -> None:
    ticket = login(client, preset="jnunez")

    root = validate(client, ticket, path=path)

    assert root.tag == "{http://www.yale.edu/tp/cas}serviceResponse"
    assert root.findtext("cas:authenticationSuccess/cas:user", namespaces=CAS_NS) == "jnunez"
    assert _attribute(root, "_id") == "64f1a2b3c4d5e6f7a8b9c002"
    assert _attribute(root, "names") == "Juan Ignacio"
    # Tildes y enie: se leen de los bytes, asi que tienen que viajar en UTF-8.
    assert _attribute(root, "lastNames") == "Núñez Peña"
    assert _attribute(root, "isFromNewLogin") == "true"


def test_el_segundo_uso_de_un_ticket_es_invalid_ticket(client: TestClient) -> None:
    ticket = login(client)
    validate(client, ticket)

    assert failure_code(validate(client, ticket)) == "INVALID_TICKET"


def test_un_ticket_inexistente_es_invalid_ticket(client: TestClient) -> None:
    assert failure_code(validate(client, "ST-inventado")) == "INVALID_TICKET"


def test_el_ticket_vence_a_los_10_segundos(client: TestClient, clock: ManualClock) -> None:
    vigente = login(client)
    # El segundo, de la sesion ya abierta: un login nuevo anularia el primero.
    vencido = ticket_from(client.get("/login", params={"service": SERVICE}).headers["location"])

    clock.advance(9.9)
    assert failure_code(validate(client, vigente)) is None
    clock.advance(0.1)
    assert failure_code(validate(client, vencido)) == "INVALID_TICKET"


def test_el_vencimiento_es_configurable(make_client, clock: ManualClock) -> None:
    client = make_client(ticket_ttl_seconds=120)
    ticket = login(client)

    clock.advance(60)

    assert failure_code(validate(client, ticket)) is None


def test_otro_service_es_invalid_service_y_consume_el_ticket(
    client: TestClient,
) -> None:
    ticket = login(client)

    assert failure_code(validate(client, ticket, service=f"{SERVICE}/otro")) == "INVALID_SERVICE"
    # Como en CAS, el intento fallido lo anula.
    assert failure_code(validate(client, ticket)) == "INVALID_TICKET"


def test_sin_service_o_ticket_es_invalid_request(client: TestClient) -> None:
    for params in ({"service": SERVICE}, {"ticket": "ST-x"}, {}):
        response = client.get("/p3/proxyValidate", params=params)
        assert response.status_code == 200
        assert 'code="INVALID_REQUEST"' in response.text


def test_un_ticket_de_la_sesion_ya_abierta_no_es_de_login_nuevo(
    client: TestClient,
) -> None:
    login(client)
    location = client.get("/login", params={"service": SERVICE}).headers["location"]

    root = validate(client, location.split("ticket=")[1])

    assert _attribute(root, "isFromNewLogin") == "false"


def test_sin_names_ni_lastnames_no_se_mandan_esos_atributos(client: TestClient) -> None:
    root = validate(client, login(client, preset="lperez"))

    assert _attribute(root, "_id") == "64f1a2b3c4d5e6f7a8b9c003"
    assert _attribute(root, "names") is None
    assert _attribute(root, "lastNames") is None


def test_otro_usuario_usa_el_id_como_user_y_escapa_los_valores(
    client: TestClient,
) -> None:
    ticket = login(client, _id="abc-123", names="Ana <b> & Co", lastNames="")

    root = validate(client, ticket)

    assert root.findtext("cas:authenticationSuccess/cas:user", namespaces=CAS_NS) == "abc-123"
    assert _attribute(root, "_id") == "abc-123"
    assert _attribute(root, "names") == "Ana <b> & Co"
    assert _attribute(root, "lastNames") is None
