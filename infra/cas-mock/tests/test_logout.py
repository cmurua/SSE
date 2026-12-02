# GET /logout: cierra la sesion simulada, avisa el Single Logout y vuelve al
# service.
from xml.etree import ElementTree as ET

import httpx
from fastapi.testclient import TestClient

from cas_mock.main import SESSION_COOKIE
from tests.conftest import SloRecorder
from tests.helpers import SERVICE, failure_code, login, validate

SAMLP_NS = {"samlp": "urn:oasis:names:tc:SAML:2.0:protocol"}
AFTER_LOGOUT = "http://localhost:5173/login"


def test_logout_redirige_y_el_siguiente_login_vuelve_a_pedir_el_usuario(
    client: TestClient,
) -> None:
    login(client)

    response = client.get("/logout", params={"service": AFTER_LOGOUT})

    assert response.status_code == 302
    assert response.headers["location"] == AFTER_LOGOUT
    assert f'{SESSION_COOKIE}=""' in response.headers["set-cookie"]
    assert client.get("/login", params={"service": SERVICE}).status_code == 200


def test_slo_avisa_cada_ticket_emitido_en_la_sesion(make_client, slo: SloRecorder) -> None:
    client = make_client(slo_target_base="http://backend:8000")
    first = login(client)
    validate(client, first)
    second = client.get("/login", params={"service": SERVICE}).headers["location"]
    second = second.split("ticket=")[1]

    client.get("/logout", params={"service": AFTER_LOGOUT})

    # Al origen de SLO_TARGET_BASE, con el path del service.
    assert [str(r.url) for r in slo.requests] == ["http://backend:8000/api/v1/auth/validate"] * 2
    assert all(r.method == "POST" for r in slo.requests)
    indexes = []
    for body in slo.logout_requests():
        root = ET.fromstring(body)
        assert root.tag == "{urn:oasis:names:tc:SAML:2.0:protocol}LogoutRequest"
        indexes.append(root.findtext("samlp:SessionIndex", namespaces=SAMLP_NS))
    assert sorted(indexes) == sorted([first, second])


def test_sin_slo_target_base_avisa_al_service_tal_cual(
    client: TestClient, slo: SloRecorder
) -> None:
    login(client)

    client.get("/logout")

    assert [str(r.url) for r in slo.requests] == [SERVICE]


def test_slo_deshabilitado_no_manda_nada(make_client, slo: SloRecorder) -> None:
    client = make_client(slo_enabled=False)
    login(client)

    response = client.get("/logout", params={"service": AFTER_LOGOUT})

    assert response.status_code == 302
    assert slo.requests == []


def test_un_service_que_no_responde_no_frena_el_logout(
    client: TestClient, slo: SloRecorder
) -> None:
    slo.error = httpx.ConnectError("sin backend")
    login(client)

    response = client.get("/logout", params={"service": AFTER_LOGOUT})

    assert response.status_code == 302
    assert len(slo.requests) == 1


def test_logout_anula_los_tickets_sin_validar(client: TestClient) -> None:
    ticket = login(client)

    client.get("/logout")

    assert failure_code(validate(client, ticket)) == "INVALID_TICKET"


def test_logout_sin_sesion_igual_redirige(client: TestClient, slo: SloRecorder) -> None:
    response = client.get("/logout", params={"service": AFTER_LOGOUT})

    assert response.status_code == 302
    assert slo.requests == []


def test_logout_sin_service_muestra_la_pagina_de_cierre(client: TestClient) -> None:
    login(client)

    response = client.get("/logout")

    assert response.status_code == 200
    assert "Se cerró la sesión simulada" in response.text
