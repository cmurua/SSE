# Validador de tickets de CAS y lectura del Single Logout. CAS se simula con
# httpx.MockTransport: se prueba el request que arma el validador y como
# interpreta cada respuesta posible, sin red.
import logging
from collections.abc import Callable

import httpx
import pytest

from app.config.settings import Settings
from app.core.exceptions import CasUnavailableError
from app.domains.auth.cas import (
    CasIdentity,
    CasTicketValidator,
    FakeTicketValidator,
    parse_logout_request,
)

TICKET = "ST-1-a8Kd93LxQpZr7Yt2-cas"
SERVICE_URL = "http://localhost:5173"
VALIDATE_URL = f"{SERVICE_URL}/api/v1/auth/validate"

Handler = Callable[[httpx.Request], httpx.Response]


@pytest.fixture(autouse=True)
def _sin_variables_de_cas(monkeypatch: pytest.MonkeyPatch) -> None:
    # Dentro de Docker el contenedor trae las de desarrollo (env_file).
    for name in ("CAS_URL", "CAS_INTERNAL_URL", "CAS_SERVICE_URL", "CAS_TIMEOUT_SECONDS"):
        monkeypatch.delenv(name, raising=False)


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "database_url": "postgresql+psycopg://u:p@db:5432/sse",
        "jwt_secret": "x" * 32,
        "cas_url": "http://localhost:8081",
        "cas_internal_url": "http://cas-mock:8081",
        "cas_service_url": SERVICE_URL,
        "cas_timeout_seconds": 3,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def make_validator(handler: Handler, **settings_overrides: object) -> CasTicketValidator:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return CasTicketValidator(make_settings(**settings_overrides), client=client)


def respond(body: str, status_code: int = 200) -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, text=body)

    return handler


def success_xml(user: str = "jperez", attributes: str = "") -> str:
    return f"""<cas:serviceResponse xmlns:cas="http://www.yale.edu/tp/cas">
  <cas:authenticationSuccess>
    <cas:user>{user}</cas:user>
    <cas:attributes>{attributes}</cas:attributes>
  </cas:authenticationSuccess>
</cas:serviceResponse>"""


def failure_xml(code: str) -> str:
    return f"""<cas:serviceResponse xmlns:cas="http://www.yale.edu/tp/cas">
  <cas:authenticationFailure code="{code}">Ticket {TICKET} not recognized</cas:authenticationFailure>
</cas:serviceResponse>"""


FULL_ATTRIBUTES = (
    "<cas:_id>20123456</cas:_id>"
    "<cas:names>Juan Carlos</cas:names>"
    "<cas:lastNames>Perez</cas:lastNames>"
)


# --- Exito ------------------------------------------------------------------


async def test_un_ticket_valido_devuelve_la_identidad():
    validator = make_validator(respond(success_xml(attributes=FULL_ATTRIBUTES)))

    identity = await validator.validate(TICKET)

    assert identity == CasIdentity(
        user_id="20123456", cas_user="jperez", names="Juan Carlos", last_names="Perez"
    )
    assert identity.full_name == "Juan Carlos Perez"


async def test_de_un_atributo_repetido_se_toma_el_primer_valor():
    attributes = (
        "<cas:_id>20123456</cas:_id><cas:_id>99999999</cas:_id>"
        "<cas:names>Juan</cas:names><cas:names>Otro</cas:names>"
        "<cas:lastNames>Perez</cas:lastNames><cas:lastNames>Gomez</cas:lastNames>"
    )
    validator = make_validator(respond(success_xml(attributes=attributes)))

    identity = await validator.validate(TICKET)

    assert identity is not None
    assert (identity.user_id, identity.names, identity.last_names) == ("20123456", "Juan", "Perez")


async def test_sin_nombres_el_nombre_completo_es_el_usuario_de_cas():
    validator = make_validator(respond(success_xml(attributes="<cas:_id>20123456</cas:_id>")))

    identity = await validator.validate(TICKET)

    assert identity is not None
    assert identity.names is None
    assert identity.last_names is None
    assert identity.full_name == "jperez"


@pytest.mark.parametrize(
    ("encoding", "content_type"),
    [
        # Sin charset en el header: httpx no sabria como decodificarlo.
        ("utf-8", "application/xml"),
        # El XML declara Latin-1 y el header no dice nada.
        ("iso-8859-1", "application/xml"),
        # El header miente: manda el encoding que declara el XML.
        ("utf-8", "text/xml; charset=ISO-8859-1"),
    ],
)
async def test_los_nombres_con_tildes_y_enie_llegan_intactos(encoding: str, content_type: str):
    attributes = (
        "<cas:_id>20123456</cas:_id>"
        "<cas:names>Jos\u00e9 Mar\u00eda</cas:names>"
        "<cas:lastNames>Mu\u00f1oz</cas:lastNames>"
    )
    body = f'<?xml version="1.0" encoding="{encoding}"?>' + success_xml(attributes=attributes)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, content=body.encode(encoding), headers={"content-type": content_type}
        )

    identity = await make_validator(handler).validate(TICKET)

    assert identity is not None
    assert identity.full_name == "Jos\u00e9 Mar\u00eda Mu\u00f1oz"


def test_con_un_solo_nombre_el_nombre_completo_usa_ese():
    identity = CasIdentity(user_id="1", cas_user="jperez", names=None, last_names="Perez")

    assert identity.full_name == "Perez"


# --- El request a CAS -------------------------------------------------------


async def test_consulta_proxy_validate_con_la_service_url_del_backend():
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text=success_xml(attributes=FULL_ATTRIBUTES))

    await make_validator(handler).validate(TICKET)

    [request] = requests
    assert request.method == "GET"
    assert request.url.copy_with(query=None) == "http://cas-mock:8081/p3/proxyValidate"
    # Textualmente la misma que se manda al /login de CAS.
    assert request.url.params["service"] == VALIDATE_URL
    assert request.url.params["ticket"] == TICKET
    assert request.extensions["timeout"]["read"] == 3


async def test_sin_url_interna_consulta_la_url_publica_de_cas():
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text=success_xml(attributes=FULL_ATTRIBUTES))

    await make_validator(
        handler, cas_internal_url=None, cas_url="https://autenticar.unc.edu.ar/"
    ).validate(TICKET)

    assert requests[0].url.copy_with(query=None) == "https://autenticar.unc.edu.ar/p3/proxyValidate"


# --- Rechazo ----------------------------------------------------------------


@pytest.mark.parametrize("code", ["INVALID_TICKET", "INVALID_SERVICE"])
async def test_un_ticket_rechazado_devuelve_none_y_loguea_el_code(
    code: str, caplog: pytest.LogCaptureFixture
):
    validator = make_validator(respond(failure_xml(code)))

    with caplog.at_level(logging.INFO, logger="app.domains.auth.cas.validator"):
        assert await validator.validate(TICKET) is None

    assert code in caplog.text


@pytest.mark.parametrize("ticket", ["", "PT-1-abc", "TGT-1-abc", "st-1-abc", "basura"])
async def test_un_ticket_que_no_es_de_servicio_se_rechaza_sin_llamar_a_cas(ticket: str):
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("No deberia consultar a CAS")

    assert await make_validator(handler).validate(ticket) is None


# --- CAS no disponible ------------------------------------------------------


async def test_un_timeout_es_cas_no_disponible():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    with pytest.raises(CasUnavailableError):
        await make_validator(handler).validate(TICKET)


async def test_un_error_de_red_es_cas_no_disponible():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    with pytest.raises(CasUnavailableError):
        await make_validator(handler).validate(TICKET)


@pytest.mark.parametrize("status_code", [500, 503, 404, 302])
async def test_un_status_distinto_de_200_es_cas_no_disponible(status_code: int):
    validator = make_validator(respond(success_xml(attributes=FULL_ATTRIBUTES), status_code))

    with pytest.raises(CasUnavailableError):
        await validator.validate(TICKET)


@pytest.mark.parametrize(
    "body",
    [
        "<cas:serviceResponse xmlns:cas='http://www.yale.edu/tp/cas'><cas:authenticationSuccess>",
        "<html><body>Mantenimiento</body></html>",
        "",
        # Un exito valido, pero dentro de algo que no es una respuesta de CAS.
        f"""<otro xmlns:cas="http://www.yale.edu/tp/cas"><cas:authenticationSuccess>
  <cas:user>jperez</cas:user><cas:attributes>{FULL_ATTRIBUTES}</cas:attributes>
</cas:authenticationSuccess></otro>""",
    ],
    ids=["xml-cortado", "html", "vacio", "raiz-ajena"],
)
async def test_una_respuesta_que_no_es_de_validacion_es_cas_no_disponible(body: str):
    with pytest.raises(CasUnavailableError):
        await make_validator(respond(body)).validate(TICKET)


async def test_un_xml_con_entidades_se_rechaza():
    # "Billion laughs": el parser estandar expandiria las entidades.
    body = """<?xml version="1.0"?>
<!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;">]>
<cas:serviceResponse xmlns:cas="http://www.yale.edu/tp/cas">
  <cas:authenticationSuccess><cas:user>&lol2;</cas:user></cas:authenticationSuccess>
</cas:serviceResponse>"""

    with pytest.raises(CasUnavailableError):
        await make_validator(respond(body)).validate(TICKET)


async def test_un_exito_sin_id_es_cas_no_disponible_y_se_loguea_como_error(
    caplog: pytest.LogCaptureFixture,
):
    attributes = "<cas:names>Juan</cas:names><cas:lastNames>Perez</cas:lastNames>"
    validator = make_validator(respond(success_xml(attributes=attributes)))

    with (
        caplog.at_level(logging.INFO, logger="app.domains.auth.cas.validator"),
        pytest.raises(CasUnavailableError),
    ):
        await validator.validate(TICKET)

    assert any(
        record.levelno == logging.ERROR and "_id" in record.getMessage()
        for record in caplog.records
    )


async def test_un_exito_sin_atributos_es_cas_no_disponible():
    body = """<cas:serviceResponse xmlns:cas="http://www.yale.edu/tp/cas">
  <cas:authenticationSuccess><cas:user>jperez</cas:user></cas:authenticationSuccess>
</cas:serviceResponse>"""

    with pytest.raises(CasUnavailableError):
        await make_validator(respond(body)).validate(TICKET)


# --- El ticket no se loguea -------------------------------------------------


@pytest.mark.parametrize(
    "handler",
    [
        respond(failure_xml("INVALID_TICKET")),
        respond("", status_code=500),
        respond("<no es xml"),
        respond(success_xml(attributes="<cas:names>Juan</cas:names>")),
    ],
    ids=["rechazo", "500", "xml-malformado", "sin-id"],
)
async def test_el_validador_no_loguea_el_ticket_completo(
    handler: Handler, caplog: pytest.LogCaptureFixture
):
    with caplog.at_level(logging.DEBUG, logger="app.domains.auth.cas.validator"):
        try:
            await make_validator(handler).validate(TICKET)
        except CasUnavailableError:
            pass

    own_records = [r for r in caplog.records if r.name == "app.domains.auth.cas.validator"]
    assert own_records
    for record in own_records:
        assert TICKET not in record.getMessage()
        assert TICKET[:8] in record.getMessage()


async def test_un_ticket_invalido_no_puede_falsificar_lineas_de_log(
    caplog: pytest.LogCaptureFixture,
):
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("No deberia consultar a CAS")

    with caplog.at_level(logging.DEBUG, logger="app.domains.auth.cas.validator"):
        await make_validator(handler).validate("x\nERROR falso")

    assert caplog.records
    assert all("\n" not in record.getMessage() for record in caplog.records)


# --- Single Logout ----------------------------------------------------------


def logout_request(session_index: str) -> str:
    return f"""<samlp:LogoutRequest xmlns:samlp="urn:oasis:names:tc:SAML:2.0:protocol"
    xmlns:saml="urn:oasis:names:tc:SAML:2.0:assertion" ID="LR-1-abc" Version="2.0"
    IssueInstant="2026-12-02T12:00:00Z">
  <saml:NameID>@NOT_USED@</saml:NameID>
  {session_index}
</samlp:LogoutRequest>"""


def test_el_logout_request_devuelve_el_ticket_de_la_sesion():
    value = logout_request(f"<samlp:SessionIndex>{TICKET}</samlp:SessionIndex>")

    assert parse_logout_request(value) == TICKET


@pytest.mark.parametrize(
    "declaration",
    ['<?xml version="1.0"?>', '<?xml version="1.0" encoding="UTF-8"?>'],
)
def test_el_logout_request_acepta_la_declaracion_xml(declaration: str):
    value = declaration + logout_request(f"<samlp:SessionIndex>{TICKET}</samlp:SessionIndex>")

    assert parse_logout_request(value) == TICKET


@pytest.mark.parametrize(
    "value",
    [
        "",
        "<samlp:LogoutRequest",
        logout_request(""),
        logout_request("<samlp:SessionIndex>  </samlp:SessionIndex>"),
        # SessionIndex sin el namespace de SAML: no es un logoutRequest valido.
        logout_request(f"<SessionIndex>{TICKET}</SessionIndex>"),
        # Un SessionIndex dentro de algo que no es un LogoutRequest.
        f"""<samlp:Otro xmlns:samlp="urn:oasis:names:tc:SAML:2.0:protocol">
  <samlp:SessionIndex>{TICKET}</samlp:SessionIndex>
</samlp:Otro>""",
        """<?xml version="1.0"?><!DOCTYPE x [<!ENTITY st "ST-1-x">]>
<samlp:LogoutRequest xmlns:samlp="urn:oasis:names:tc:SAML:2.0:protocol">
  <samlp:SessionIndex>&st;</samlp:SessionIndex>
</samlp:LogoutRequest>""",
    ],
    ids=[
        "vacio",
        "malformado",
        "sin-session-index",
        "session-index-vacio",
        "sin-namespace",
        "raiz-ajena",
        "con-entidades",
    ],
)
def test_un_logout_request_invalido_devuelve_none(value: str):
    assert parse_logout_request(value) is None


# --- FakeTicketValidator ----------------------------------------------------

IDENTITY = CasIdentity(user_id="20123456", cas_user="jperez", names="Juan", last_names="Perez")


async def test_el_fake_devuelve_la_identidad_una_sola_vez():
    validator = FakeTicketValidator({TICKET: IDENTITY})

    assert await validator.validate(TICKET) == IDENTITY
    assert await validator.validate(TICKET) is None


async def test_el_fake_rechaza_un_ticket_desconocido():
    assert await FakeTicketValidator({TICKET: IDENTITY}).validate("ST-otro") is None


async def test_el_fake_lanza_la_excepcion_mapeada():
    validator = FakeTicketValidator({TICKET: CasUnavailableError("caido")})

    with pytest.raises(CasUnavailableError):
        await validator.validate(TICKET)
