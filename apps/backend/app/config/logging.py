# Configuracion de logging estructurado. TODO: definir formato JSON para
# facilitar la correlacion con app/domains/audit (RNF03 - trazabilidad).
import logging
import re
from collections.abc import Iterable

import httpx

# Loggers que escriben la URL completa, query string incluida: uvicorn.access
# en cada request HTTP, uvicorn.error en cada handshake WebSocket
# ('"WebSocket /ruta?..." [accepted]') y httpx en cada request saliente
# ('HTTP Request: GET https://...'), como la validacion del ticket de CAS.
_URL_LOGGERS = ("uvicorn.access", "uvicorn.error", "httpx")


class RedactQueryParamsFilter(logging.Filter):
    """Enmascara el valor de ciertos parametros de query en los logs.

    Existe por el ticket de CAS, que viaja en la URL de ida y vuelta: en
    GET /auth/validate?ticket=... (uvicorn.access) y en la validacion contra
    CAS (httpx, ver app/domains/auth/cas/validator.py). Sin esto, cualquiera
    con acceso a los logs podria abrir una sesion con un ticket todavia sin
    usar.

    La sesion no necesita esto: viaja en una cookie, y nadie loguea headers.

    Reescribe los argumentos uno por uno en vez de formatear el mensaje,
    porque el AccessFormatter de uvicorn espera `record.args` como la tupla
    original de cinco elementos.
    """

    def __init__(self, params: Iterable[str]) -> None:
        super().__init__()
        names = "|".join(re.escape(param) for param in params)
        self._pattern = re.compile(rf"([?&](?:{names})=)[^&#\s\"]*")

    def _redact(self, value):
        # httpx pasa la URL como httpx.URL, no como str. Pasarla a str no
        # cambia el mensaje: el formato la usa con %s.
        if isinstance(value, httpx.URL):
            value = str(value)
        if isinstance(value, str):
            return self._pattern.sub(r"\1[REDACTED]", value)
        return value

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = self._redact(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(self._redact(arg) for arg in record.args)
        return True


def configure_logging(level: str = "INFO", *, redact_query_params: Iterable[str] = ()) -> None:
    logging.basicConfig(level=level)

    params = tuple(redact_query_params)
    if not params:
        return
    for name in _URL_LOGGERS:
        logger = logging.getLogger(name)
        # Idempotente: con `--reload` o en tests el modulo puede configurarse
        # mas de una vez y no tiene sentido apilar filtros iguales.
        if not any(isinstance(f, RedactQueryParamsFilter) for f in logger.filters):
            logger.addFilter(RedactQueryParamsFilter(params))
