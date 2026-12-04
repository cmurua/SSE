# Payload del mensaje SERMO y su parseo tolerante.
#
# SUPUESTO: la forma exacta del mensaje que publica la FPGA todavia no esta
# confirmada con quien la programa. Por eso `parse_sermo_payload()` acepta dos
# formas: el JSON documentado en docs/architecture/mqtt-protocol.md y un
# payload minimo de un solo valor ("1"/"0", "on"/"off", "true"/"false"), que es
# lo que suele emitir un dispositivo embebido al que se le pide simplicidad.
# Aceptar ambas hoy evita que un desacuerdo de formato bloquee el desarrollo;
# cuando el contrato se confirme, se puede restringir (ver ADR 0004).
from __future__ import annotations

import json
import logging
import re
from datetime import datetime

from pydantic import BaseModel, ValidationError, ValidationInfo, field_validator

from app.core.exceptions import DomainError

logger = logging.getLogger(__name__)


class InvalidSermoPayloadError(DomainError):
    """El mensaje recibido en el topico SERMO no es interpretable."""


#: Largo maximo de cada metadato, ya saneado. Lo que sobra se descarta.
METADATA_MAX_LENGTHS = {"name": 200, "operator": 120, "notes": 2000}
# Caracteres de control (C0, DEL y C1). Postgres rechaza el NUL en un texto,
# y ese error es de la base: el reintento de ReactorStateService lo tomaria
# por una caida y no aplicaria nunca la transicion.
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f-\x9f]+")


def sanitize_text(value: object, max_length: int) -> str | None:
    """Texto apto para guardar: sin caracteres de control ni espacios
    alrededor, y recortado a `max_length`. None si no es texto o queda vacio."""
    if not isinstance(value, str):
        return None
    cleaned = _CONTROL_CHARS.sub(" ", value).strip()
    if len(cleaned) > max_length:
        logger.warning(
            "Metadato de SERMO de %d caracteres: se recorta a %d.", len(cleaned), max_length
        )
        cleaned = cleaned[:max_length].rstrip()
    return cleaned or None


class OperationMetadata(BaseModel):
    """Datos opcionales del ensayo que arranca.

    La FPGA real casi seguro NO los envie: es un dispositivo que senaliza
    "el reactor opera", no el sistema que sabe como se llama el ensayo ni
    quien lo conduce. Se acepta igual porque el simulador si los manda, y
    porque deja abierta la puerta a que otro publicador los agregue sin
    cambiar el contrato. Cuando faltan, el backend genera un nombre por
    defecto (ver ReactorStateService).

    Nunca invalidan el mensaje: un metadato que no es texto se ignora, y uno
    con caracteres de control o demasiado largo se sanea (ver sanitize_text).
    Perder la transicion de SERMO por el nombre del ensayo seria peor que
    guardarlo sin nombre.
    """

    name: str | None = None
    operator: str | None = None
    notes: str | None = None

    @field_validator("name", "operator", "notes", mode="before")
    @classmethod
    def _sanitize(cls, value: object, info: ValidationInfo) -> str | None:
        return sanitize_text(value, METADATA_MAX_LENGTHS[info.field_name])


class SermoSignal(BaseModel):
    """Mensaje del topico SERMO ya normalizado."""

    sermo: bool
    # Instante en que la FPGA detecto el cambio. Puede no venir; en ese caso
    # el backend usa su propio reloj. No se usa para ordenar mensajes: el
    # orden lo garantiza el broker sobre una unica conexion. Tampoco se toma
    # tal cual como inicio o fin de la operacion: ReactorStateService no
    # acepta una hora futura (ver _event_time).
    timestamp: datetime | None = None
    source: str | None = None
    operation: OperationMetadata | None = None

    @field_validator("operation", mode="before")
    @classmethod
    def _operation_must_be_object(cls, value: object) -> object:
        # Como los campos de OperationMetadata: un `operation` que no es un
        # objeto se ignora en vez de invalidar el mensaje entero.
        return value if isinstance(value, (dict, OperationMetadata)) else None


# Valores aceptados en la forma corta, en minusculas.
_TRUTHY = {"1", "true", "on", "yes", "sermo", "operacion", "operando"}
_FALSY = {"0", "false", "off", "no", "detenido", "parado"}


def parse_sermo_payload(payload: bytes | str) -> SermoSignal:
    """Convierte el payload crudo del broker en un SermoSignal.

    Lanza InvalidSermoPayloadError si no se puede interpretar. El llamador
    debe descartar el mensaje y seguir escuchando: un payload invalido no es
    razon para cortar la suscripcion, porque dejaria de verse la proxima
    transicion valida.
    """
    if isinstance(payload, bytes):
        try:
            text = payload.decode("utf-8")
        except UnicodeDecodeError as error:
            raise InvalidSermoPayloadError(f"payload no es UTF-8: {payload!r}") from error
    else:
        text = payload

    text = text.strip()
    if not text:
        # Un payload vacio retenido es como el broker borra un mensaje
        # retenido. No es un error ni es "SERMO = false": es "no se sabe".
        raise InvalidSermoPayloadError("payload vacio (borrado del mensaje retenido)")

    # Forma corta antes que JSON: "1" y "0" tambien son JSON valido, pero
    # como numeros, y el significado que queremos es el de la forma corta.
    normalized = text.lower()
    if normalized in _TRUTHY:
        return SermoSignal(sermo=True)
    if normalized in _FALSY:
        return SermoSignal(sermo=False)

    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise InvalidSermoPayloadError(f"payload no reconocido: {text!r}") from error

    if not isinstance(data, dict):
        raise InvalidSermoPayloadError(f"se esperaba un objeto JSON, llego {type(data).__name__}")

    try:
        return SermoSignal.model_validate(data)
    except ValidationError as error:
        raise InvalidSermoPayloadError(f"JSON sin campo `sermo` valido: {text!r}") from error
