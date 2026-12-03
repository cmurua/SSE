# Middleware CSRF de app/main.py: todo request que modifica estado bajo
# /api/v1 tiene que traer `X-Client-Ajax: 1`. Responde antes de llegar al
# router, asi que no hace falta ni sesion ni base.
import pytest
from fastapi.testclient import TestClient

from app.main import app

FORBIDDEN = {"detail": "Falta el header X-Client-Ajax"}


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_sin_el_header_un_request_que_modifica_estado_devuelve_403(
    client: TestClient, method: str
):
    response = client.request(method, "/api/v1/exports/log", json={})

    assert response.status_code == 403
    assert response.json() == FORBIDDEN


def test_el_header_tiene_que_valer_1(client: TestClient):
    response = client.post("/api/v1/exports/log", json={}, headers={"X-Client-Ajax": "0"})

    assert response.status_code == 403


def test_con_el_header_el_request_llega_al_router(client: TestClient):
    response = client.post("/api/v1/exports/log", json={}, headers={"X-Client-Ajax": "1"})

    # Sin sesion: el que contesta ya es el endpoint, no el middleware.
    assert response.status_code == 418


def test_get_no_lo_necesita(client: TestClient):
    # 418 y no 403: lo que falta es la sesion, no el header. Un GET es una
    # navegacion posible (/auth/login, /auth/validate) y no modifica estado.
    assert client.get("/api/v1/auth/me").status_code == 418


def test_el_single_logout_de_cas_esta_exceptuado(client: TestClient):
    # Lo manda el servidor de CAS, que no conoce el header. Un aviso que no se
    # entiende responde 202: lo que importa es que llego al endpoint.
    response = client.post("/api/v1/auth/validate", data={"logoutRequest": "<x/>"})

    assert response.status_code == 202


def test_fuera_de_la_api_no_aplica(client: TestClient):
    assert client.post("/health").status_code == 405


def test_un_prefijo_parecido_no_cuenta_como_la_api(client: TestClient):
    assert client.post("/api/v10/algo").status_code == 404
