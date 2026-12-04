# El parseo del payload es la frontera con un sistema que no controlamos (la
# FPGA) y cuyo formato exacto todavia no esta confirmado. Es el lugar donde
# conviene ser explicito sobre que se acepta y que no.
import pytest

from app.mqtt.schemas import (
    METADATA_MAX_LENGTHS,
    InvalidSermoPayloadError,
    parse_sermo_payload,
)


@pytest.mark.parametrize("payload", [b"1", b"true", b"on", b"ON", b" True ", b"operando"])
def test_forma_corta_verdadera(payload):
    assert parse_sermo_payload(payload).sermo is True


@pytest.mark.parametrize("payload", [b"0", b"false", b"off", b"OFF", b" no ", b"detenido"])
def test_forma_corta_falsa(payload):
    assert parse_sermo_payload(payload).sermo is False


def test_json_completo():
    signal = parse_sermo_payload(
        b'{"sermo": true, "timestamp": "2026-09-30T12:00:00Z", "source": "fpga-ra0"}'
    )
    assert signal.sermo is True
    assert signal.source == "fpga-ra0"
    assert signal.timestamp is not None


def test_json_con_metadatos_de_operacion():
    signal = parse_sermo_payload(
        b'{"sermo": true, "operation": {"name": "Practica", "operator": "Dr. Perez"}}'
    )
    assert signal.operation is not None
    assert signal.operation.name == "Practica"
    assert signal.operation.operator == "Dr. Perez"
    assert signal.operation.notes is None


def test_json_sin_metadatos_deja_operation_en_none():
    assert parse_sermo_payload(b'{"sermo": false}').operation is None


def test_payload_vacio_no_es_sermo_false():
    # Un retenido vacio es como el broker borra el mensaje retenido: significa
    # "no se sabe", no "el reactor esta detenido". Interpretarlo como false
    # apagaria el tiempo real sin que nadie lo haya pedido.
    with pytest.raises(InvalidSermoPayloadError):
        parse_sermo_payload(b"   ")


@pytest.mark.parametrize(
    "payload",
    [
        b"quizas",                       # texto no reconocido
        b'{"estado": true}',             # JSON sin el campo sermo
        b'{"sermo": "quizas"}',          # sermo no booleanizable
        b"[1, 2, 3]",                    # JSON que no es objeto
        b"\xff\xfe",                     # bytes que no son UTF-8
    ],
)
def test_payloads_invalidos(payload):
    with pytest.raises(InvalidSermoPayloadError):
        parse_sermo_payload(payload)


# --- Metadatos del ensayo ------------------------------------------------------
# Llegan de un publicador que no controlamos y terminan en `operations`. Nunca
# invalidan el mensaje: perder la transicion de SERMO por el nombre del ensayo
# seria peor que guardarlo sin nombre.


def test_metadatos_sin_caracteres_de_control():
    # Postgres rechaza el NUL: sin sanear, abrir la operacion fallaba con un
    # error de la base que el reintento tomaba por una caida, para siempre.
    signal = parse_sermo_payload(
        b'{"sermo": true, "operation": {"name": "Pr\\u0000actica\\n1", "operator": "\\u0007"}}'
    )
    assert signal.sermo is True
    assert signal.operation.name == "Pr actica 1"
    assert signal.operation.operator is None


def test_metadatos_demasiado_largos_se_recortan():
    largo = "N" * 5000
    signal = parse_sermo_payload(
        f'{{"sermo": true, "operation": {{"name": "{largo}", "notes": "{largo}"}}}}'.encode()
    )
    assert len(signal.operation.name) == METADATA_MAX_LENGTHS["name"]
    assert len(signal.operation.notes) == METADATA_MAX_LENGTHS["notes"]


@pytest.mark.parametrize(
    "operation",
    ['{"name": 123, "operator": ["x"]}', '"un texto"', "[1, 2]", "42"],
)
def test_metadatos_invalidos_se_ignoran_sin_perder_la_senal(operation):
    signal = parse_sermo_payload(f'{{"sermo": true, "operation": {operation}}}'.encode())
    assert signal.sermo is True
    assert signal.operation is None or (
        signal.operation.name is None and signal.operation.operator is None
    )
