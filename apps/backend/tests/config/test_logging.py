# Enmascarado del ticket de CAS en los logs. El ticket viaja en la URL de
# ida y vuelta: uvicorn escribe la URL completa de GET /auth/validate?ticket=
# en el access log, y httpx la de la validacion contra CAS. Sin el filtro,
# cualquiera con acceso a los logs podria abrir una sesion con un ticket
# todavia sin usar.
import logging

import httpx

from app.config.logging import RedactQueryParamsFilter, configure_logging

TICKET = "ST-1-a8Kd93LxQpZr7Yt2-cas"


def make_record(msg: str, args: tuple, name: str = "uvicorn.access") -> logging.LogRecord:
    return logging.LogRecord(name, logging.INFO, __file__, 1, msg, args, None)


def test_enmascara_el_ticket_en_el_access_log_de_la_vuelta_de_cas():
    """El AccessFormatter de uvicorn desempaqueta exactamente cinco args."""
    args = ("127.0.0.1:5000", "GET", f"/api/v1/auth/validate?ticket={TICKET}", "1.1", 302)
    record = make_record('%s - "%s %s HTTP/%s" %d', args)

    RedactQueryParamsFilter(["ticket"]).filter(record)

    assert TICKET not in record.getMessage()
    assert len(record.args) == 5
    assert record.args[2] == "/api/v1/auth/validate?ticket=[REDACTED]"
    assert record.args[4] == 302


def test_conserva_el_resto_de_la_query():
    record = make_record("%s", (f"/x?a=1&ticket={TICKET}&b=2",))

    RedactQueryParamsFilter(["ticket"]).filter(record)

    assert record.getMessage() == "/x?a=1&ticket=[REDACTED]&b=2"


def test_no_toca_parametros_con_nombre_parecido():
    record = make_record("%s", ("/x?proxy_ticket=visible",))

    RedactQueryParamsFilter(["ticket"]).filter(record)

    assert record.getMessage() == "/x?proxy_ticket=visible"


def test_enmascara_el_ticket_de_cas_en_el_log_de_httpx():
    # httpx loguea cada request saliente con la URL como httpx.URL, no str.
    # Es el caso de la validacion del ticket contra CAS.
    url = httpx.URL(
        "http://cas-mock:8081/p3/proxyValidate", params={"service": "http://x", "ticket": TICKET}
    )
    record = make_record(
        'HTTP Request: %s %s "%s %d %s"', ("GET", url, "HTTP/1.1", 200, "OK"), name="httpx"
    )

    RedactQueryParamsFilter(["ticket"]).filter(record)

    message = record.getMessage()
    assert TICKET not in message
    assert "ticket=[REDACTED]" in message
    assert message.endswith('"HTTP/1.1 200 OK"')


def test_configure_logging_instala_el_filtro_en_los_loggers_de_urls_una_sola_vez():
    configure_logging(redact_query_params=["ticket"])
    configure_logging(redact_query_params=["ticket"])

    for name in ("uvicorn.access", "uvicorn.error", "httpx"):
        filters = logging.getLogger(name).filters
        assert sum(isinstance(f, RedactQueryParamsFilter) for f in filters) == 1
