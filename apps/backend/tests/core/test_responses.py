# ClosingStreamingResponse: el iterador y `on_close` tienen que cerrarse en el
# momento aunque el cliente corte la descarga. De eso depende que el cupo de
# descargas del usuario y el cursor de la base se liberen.
import pytest
from starlette.requests import ClientDisconnect

from app.core.responses import ClosingStreamingResponse

SCOPE = {"type": "http", "asgi": {"spec_version": "2.4"}}


class Chunks:
    """Iterador de prueba que registra si se lo cerro."""

    def __init__(self, count: int) -> None:
        self.count = count
        self.closed = False
        self.yielded = 0

    def __iter__(self):
        try:
            for i in range(self.count):
                self.yielded += 1
                yield f"bloque {i}\n"
        finally:
            self.closed = True


async def receive():
    return {"type": "http.request", "body": b"", "more_body": False}


async def test_envio_completo_cierra_y_llama_on_close():
    chunks, calls, sent = Chunks(3), [], []

    async def send(message):
        sent.append(message)

    response = ClosingStreamingResponse(chunks, on_close=lambda: calls.append(1))
    await response(SCOPE, receive, send)

    assert b"".join(m.get("body", b"") for m in sent) == b"bloque 0\nbloque 1\nbloque 2\n"
    assert chunks.closed is True
    assert calls == [1]


async def test_cliente_que_corta_cierra_el_iterador_y_llama_on_close():
    chunks, calls = Chunks(1000), []
    bodies = 0

    async def send(message):
        nonlocal bodies
        if message["type"] == "http.response.body":
            bodies += 1
            if bodies == 2:
                raise OSError("el cliente se fue")

    response = ClosingStreamingResponse(chunks, on_close=lambda: calls.append(1))
    with pytest.raises(ClientDisconnect):
        await response(SCOPE, receive, send)

    # Se corto a mitad de camino, y aun asi todo se libero sin esperar al GC.
    assert chunks.yielded < 1000
    assert chunks.closed is True
    assert calls == [1]


async def test_on_close_corre_aunque_cerrar_el_iterador_falle():
    calls = []

    def broken():
        try:
            yield "a"
            yield "b"
        finally:
            raise RuntimeError("falla al cerrar")

    async def send(message):
        if message["type"] == "http.response.body" and message.get("body") == b"a":
            raise OSError("el cliente se fue")

    response = ClosingStreamingResponse(broken(), on_close=lambda: calls.append(1))
    with pytest.raises(ClientDisconnect):
        await response(SCOPE, receive, send)
    assert calls == [1]
