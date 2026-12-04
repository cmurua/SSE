# Criterio de aceptacion de la tarea 1.8: todo endpoint REST de la API exige
# sesion. Se recorren los endpoints de la app y no una lista escrita a mano,
# asi uno nuevo que se olvide de `user: CurrentUser` hace fallar este test.
# Salen del esquema OpenAPI y no de `app.routes`, que segun la version de
# FastAPI anida los routers incluidos.
import re

import pytest
from fastapi.testclient import TestClient

from app.main import API_PREFIX, app
from tests.sessions import AJAX_HEADERS

# Los que abren o cierran la sesion: no pueden exigirla. El POST de
# /validate es el Single Logout, que manda CAS y no el navegador.
PUBLIC = {
    ("GET", f"{API_PREFIX}/auth/login"),
    ("GET", f"{API_PREFIX}/auth/validate"),
    ("POST", f"{API_PREFIX}/auth/validate"),
    ("GET", f"{API_PREFIX}/auth/logout"),
}


def api_endpoints() -> list[tuple[str, str]]:
    return [
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        if path.startswith(f"{API_PREFIX}/")
        for method in operations
        if (method.upper(), path) not in PUBLIC
    ]


def test_la_lista_de_endpoints_no_esta_vacia():
    # Si cambiara el prefijo, el test de abajo pasaria sin probar nada.
    assert len(api_endpoints()) >= 5


@pytest.mark.parametrize(("method", "path"), api_endpoints())
def test_sin_sesion_responde_418(method: str, path: str):
    url = re.sub(r"\{[^}]+\}", "OP-2025-001", path)

    # Con X-Client-Ajax para que el que responda sea el endpoint y no el
    # middleware CSRF. Sin `with`: sin lifespan ni base, y no hacen falta.
    response = TestClient(app).request(method, url, headers=AJAX_HEADERS)

    assert response.status_code == 418, response.text
    assert response.json() == {
        "detail": "Sesión inexistente o vencida",
        "code": "session_required",
    }
