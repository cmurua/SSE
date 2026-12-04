# Respuestas HTTP con comportamiento propio del SSE.
from collections.abc import Callable, Iterable
from contextlib import suppress
from typing import Any

from starlette.concurrency import iterate_in_threadpool
from starlette.responses import StreamingResponse
from starlette.types import Receive, Scope, Send


class ClosingStreamingResponse(StreamingResponse):
    """StreamingResponse de un iterador sincronico que siempre se cierra.

    Starlette no lo cierra si el cliente corta la descarga a mitad de
    camino: queda suspendido hasta que el recolector de basura lo finaliza.
    Lo que libera recursos en su `finally` (el cursor de la base) tiene que
    correr en el momento, y tambien `on_close` (p. ej. devolver el cupo de
    descargas del usuario), termine como termine el envio.

    El iterador se pasa al threadpool aca y no en Starlette para poder
    cerrarlo: el cierre corre en el event loop, cuando Starlette ya espero a
    que termine el `next()` que estaba en curso en el threadpool.
    """

    def __init__(
        self,
        content: Iterable[Any],
        *args: Any,
        on_close: Callable[[], None] | None = None,
        **kwargs: Any,
    ) -> None:
        self._sync_iterator = iter(content)
        self._on_close = on_close
        super().__init__(iterate_in_threadpool(self._sync_iterator), *args, **kwargs)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            try:
                await self.body_iterator.aclose()
                close = getattr(self._sync_iterator, "close", None)
                if close is not None:
                    # Ya recorrido o cortado: cerrarlo de nuevo no hace nada,
                    # y si falla no puede tapar el error original.
                    with suppress(Exception):
                        close()
            finally:
                if self._on_close is not None:
                    self._on_close()
