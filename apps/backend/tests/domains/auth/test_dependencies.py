# Proteccion de endpoints REST con la sesion de servidor. Se prueba contra
# GET /auth/me y no contra la funcion suelta, porque parte del contrato es de
# HTTP: el 418, su cuerpo y que el id de la sesion no salga en la respuesta.
#
# La sesion la resuelve StubAuthService (tests/sessions.py), sin base: lo que
# se prueba aca es la dependency. El servicio real, con sus vencimientos, se
# prueba en test_service.py y de punta a punta en test_router.py.
import pytest
from fastapi.testclient import TestClient

from app.config.settings import get_settings
from app.main import app
from tests.sessions import session_headers

ME = "/api/v1/auth/me"


@pytest.fixture
def client(fake_sessions: None) -> TestClient:
    # Sin `with`: no se dispara el lifespan, asi que el test no necesita el
    # broker MQTT ni la base. Lo que se prueba es la dependency, no el arranque.
    return TestClient(app)


def test_con_sesion_devuelve_el_usuario_sin_el_id_de_sesion(client: TestClient):
    response = client.get(ME, headers=session_headers("5f1a2b3c"))

    assert response.status_code == 200
    assert response.json() == {
        "id": "5f1a2b3c",
        "names": None,
        "last_names": None,
        "full_name": "5f1a2b3c",
        "idle_timeout_seconds": get_settings().session_idle_minutes * 60,
    }


def test_sin_cookie_devuelve_418(client: TestClient):
    response = client.get(ME)

    # 418 y no 401: convencion de connect-cas2, que el SPA trata como "Se
    # cerro la sesion".
    assert response.status_code == 418
    assert response.json() == {
        "detail": "Sesión inexistente o vencida",
        "code": "session_required",
    }


def test_con_una_cookie_que_no_es_una_sesion_devuelve_418(client: TestClient):
    cookie_name = get_settings().session_cookie_name

    response = client.get(ME, headers={"Cookie": f"{cookie_name}=inventada"})

    assert response.status_code == 418
    assert response.json() == {
        "detail": "Sesión inexistente o vencida",
        "code": "session_required",
    }


def test_con_la_cookie_vacia_devuelve_418(client: TestClient):
    cookie_name = get_settings().session_cookie_name

    response = client.get(ME, headers={"Cookie": f"{cookie_name}="})

    assert response.status_code == 418


def test_me_aparece_protegido_en_el_openapi(client: TestClient):
    """Que /docs muestre el candado no es cosmetico: es como el resto del
    equipo se entera de que el endpoint exige sesion."""
    schema = client.get("/openapi.json").json()

    assert "security" in schema["paths"][ME]["get"]


def test_el_id_de_sesion_no_aparece_en_el_openapi(client: TestClient):
    schema = client.get("/openapi.json").json()

    properties = schema["components"]["schemas"]["Me"]["properties"]
    assert set(properties) == {
        "id", "names", "last_names", "full_name", "idle_timeout_seconds",
    }
