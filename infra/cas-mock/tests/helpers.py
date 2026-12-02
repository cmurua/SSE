# Pasos que repiten los tests: iniciar sesion en el mock y validar un ticket.
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree as ET

from fastapi.testclient import TestClient

from cas_mock.main import SESSION_COOKIE

SERVICE = "http://localhost:5173/api/v1/auth/validate"
CAS_NS = {"cas": "http://www.yale.edu/tp/cas"}


def ticket_from(location: str) -> str:
    return parse_qs(urlsplit(location).query)["ticket"][0]


def login(client: TestClient, service: str = SERVICE, **form: str) -> str:
    """Completa el formulario (por defecto, el primer usuario de prueba) y
    devuelve el ticket con el que el mock redirige al service."""
    data = {"service": service, **(form or {"preset": "mgonzalez"})}
    response = client.post("/login", data=data)
    assert response.status_code == 303, response.text
    assert SESSION_COOKIE in response.cookies
    return ticket_from(response.headers["location"])


def validate(client: TestClient, ticket: str, service: str = SERVICE, path: str = "proxyValidate"):
    response = client.get(f"/p3/{path}", params={"service": service, "ticket": ticket})
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/xml;charset=UTF-8"
    return ET.fromstring(response.content)


def failure_code(root: ET.Element) -> str | None:
    failure = root.find("cas:authenticationFailure", CAS_NS)
    return None if failure is None else failure.get("code")
