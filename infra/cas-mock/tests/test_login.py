# GET y POST /login: el formulario, la redireccion con el ticket y la sesion
# simulada que evita volver a pedir el usuario.
from fastapi.testclient import TestClient

from cas_mock.main import SESSION_COOKIE
from cas_mock.users import PRESET_USERS
from tests.helpers import SERVICE, login


def test_sin_sesion_muestra_el_formulario_con_los_usuarios_de_prueba(
    client: TestClient,
) -> None:
    response = client.get("/login", params={"service": SERVICE})

    assert response.status_code == 200
    assert len(PRESET_USERS) == 3
    for user in PRESET_USERS.values():
        assert f'value="{user.user}"' in response.text
    assert f'name="service" value="{SERVICE}"' in response.text


def test_elegir_un_usuario_redirige_al_service_con_un_ticket(
    client: TestClient,
) -> None:
    response = client.post("/login", data={"service": SERVICE, "preset": "jnunez"})

    assert response.status_code == 303
    assert response.headers["location"].startswith(f"{SERVICE}?ticket=ST-")
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{SESSION_COOKIE}=TGT-")
    assert "HttpOnly" in cookie
    assert "samesite=lax" in cookie.lower()


def test_con_sesion_redirige_sin_mostrar_el_formulario(client: TestClient) -> None:
    first = login(client)

    response = client.get("/login", params={"service": SERVICE})

    assert response.status_code == 302
    second = response.headers["location"].removeprefix(f"{SERVICE}?ticket=")
    assert second.startswith("ST-")
    assert second != first


def test_una_cookie_desconocida_vuelve_a_pedir_el_usuario(client: TestClient) -> None:
    # Por ejemplo, despues de reiniciar el contenedor del mock.
    client.cookies.set(SESSION_COOKIE, "TGT-que-no-existe")

    response = client.get("/login", params={"service": SERVICE})

    assert response.status_code == 200
    assert "<form" in response.text


def test_un_service_con_query_recibe_el_ticket_con_ampersand(
    client: TestClient,
) -> None:
    service = f"{SERVICE}?a=1"

    response = client.post("/login", data={"service": service, "preset": "lperez"})

    assert response.headers["location"].startswith(f"{service}&ticket=ST-")


def test_otro_usuario_exige_el_id(client: TestClient) -> None:
    response = client.post("/login", data={"service": SERVICE, "names": "Ana"})

    assert response.status_code == 400
    assert "Falta el _id." in response.text
    assert SESSION_COOKIE not in response.cookies


def test_un_usuario_de_prueba_inexistente_se_rechaza(client: TestClient) -> None:
    response = client.post("/login", data={"service": SERVICE, "preset": "nadie"})

    assert response.status_code == 400
    assert SESSION_COOKIE not in response.cookies


def test_un_service_que_no_es_http_se_rechaza(client: TestClient) -> None:
    service = "javascript:alert(1)"

    assert client.get("/login", params={"service": service}).status_code == 400
    response = client.post("/login", data={"service": service, "preset": "jnunez"})
    assert response.status_code == 400
    assert "location" not in response.headers


def test_el_service_se_escapa_en_el_formulario(client: TestClient) -> None:
    response = client.get("/login", params={"service": 'http://x/"><script>alert(1)</script>'})

    assert "<script>alert(1)" not in response.text
    assert "&lt;script&gt;" in response.text


def test_sin_service_inicia_la_sesion_sin_redirigir(client: TestClient) -> None:
    response = client.post("/login", data={"preset": "mgonzalez"})

    assert response.status_code == 200
    assert "María José González" in response.text
    assert client.get("/login").status_code == 200
    assert "Sesión iniciada" in client.get("/login").text
