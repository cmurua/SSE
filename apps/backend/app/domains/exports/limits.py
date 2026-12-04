# Tope de descargas de CSV simultaneas por usuario.
#
# Generar un CSV ocupa CPU del unico proceso del backend (ver
# docs/architecture/overview.md, "Riesgos") y consultas a la base. Sin tope,
# una sola persona con muchas descargas en paralelo frenaba la API entera
# (login, historicos, el tiempo real), y antes de leer por tandas tambien
# agotaba el pool de conexiones. El tope es por usuario: una clase entera
# exportando a la vez no se estorba, cada alumno tiene su cupo.
#
# Vive en memoria del proceso, como el registro de WebSockets de cada sesion
# (app/websocket/sessions.py): vale porque el backend corre con un worker.
#
# PENDIENTE: el tope frena a una persona, no a muchas a la vez. Con muchos
# usuarios distintos descargando juntos, la generacion del CSV (CPU, en este
# mismo proceso) sigue frenando al resto de la API. La situacion medida y las
# opciones estan en docs/architecture/overview.md, "Descargas de CSV
# simultaneas".
from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager


class ExportLimitExceeded(Exception):
    """El usuario ya tiene el maximo de descargas en curso."""


class ConcurrentExportLimiter:
    """Cuenta las descargas en curso de cada usuario.

    Con lock: se toma un cupo en el endpoint (threadpool de FastAPI) y se
    devuelve desde el event loop, al terminar el envio.
    """

    def __init__(self, max_per_user: int) -> None:
        if max_per_user < 1:
            raise ValueError("max_per_user tiene que ser al menos 1")
        self._max_per_user = max_per_user
        self._in_progress: dict[str, int] = {}
        self._lock = threading.Lock()

    @property
    def max_per_user(self) -> int:
        return self._max_per_user

    def in_progress(self, user: str) -> int:
        with self._lock:
            return self._in_progress.get(user, 0)

    def acquire(self, user: str) -> Callable[[], None]:
        """Toma un cupo. Devuelve la funcion que lo libera (idempotente).

        Lanza ExportLimitExceeded si el usuario ya tiene el maximo.
        """
        with self._lock:
            current = self._in_progress.get(user, 0)
            if current >= self._max_per_user:
                raise ExportLimitExceeded(user)
            self._in_progress[user] = current + 1

        released = False

        def release() -> None:
            nonlocal released
            with self._lock:
                if released:
                    return
                released = True
                remaining = self._in_progress.get(user, 0) - 1
                if remaining > 0:
                    self._in_progress[user] = remaining
                else:
                    self._in_progress.pop(user, None)

        return release

    @contextmanager
    def slot(self, user: str) -> Iterator[Callable[[], None]]:
        """acquire() que se libera solo si lo que sigue falla antes de
        entregarle el cupo a la respuesta (p. ej. un 404)."""
        release = self.acquire(user)
        try:
            yield release
        except BaseException:
            release()
            raise

