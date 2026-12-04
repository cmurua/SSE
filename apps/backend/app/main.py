# Composition root: crea la app FastAPI, registra routers de dominio y el
# middleware CSRF. Cada dominio expone su propio router; este archivo solo
# ensambla, no contiene logica de negocio.
#
# No hay CORS: el SPA y la API se sirven bajo el mismo origen (proxy de Vite
# en desarrollo, nginx en produccion), y la cookie de sesion es de primera
# parte. Ver docs/decisions/0003-autenticacion-con-cas.md.
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, WebSocketException, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from app.api.v1.router import api_router
from app.composition import build_reactor_runtime
from app.config.logging import configure_logging
from app.config.settings import get_settings
from app.core.exceptions import (
    SessionRequiredError,
    session_required_handler,
    websocket_exception_handler,
)
from app.db.session import get_db
from app.domains.auth.cas import TICKET_QUERY_PARAM
from app.domains.reactor_state.router import publish_state_changed
from app.domains.realtime.service import RealtimeService
from app.websocket.manager import manager

settings = get_settings()
configure_logging(settings.log_level, redact_query_params=[TICKET_QUERY_PARAM])


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Arranca y detiene la ingesta de la senal SERMO.

    La suscripcion MQTT es una tarea de fondo que tiene que vivir exactamente
    lo que vive la app: atarla al lifespan es lo que garantiza que se corte al
    apagar y que no queden tareas huerfanas entre recargas de `--reload`.
    """
    runtime = build_reactor_runtime(settings)
    # Se publica en app.state para que los routers (GET /reactor-state y WS
    # /reactor-state/ws) lean el mismo servicio y no construyan una segunda
    # copia del estado.
    app.state.reactor_runtime = runtime
    app.state.reactor_state_service = runtime.state
    # Antes de start(): asi tambien se publican los primeros cambios, como el
    # aviso de que la senal empezo a llegar al conectarse al broker.
    runtime.state.register_listener(publish_state_changed)

    # Tiempo real (RF05): cada muestra guardada se reparte a los clientes de
    # realtime.samples, y al terminar la operacion se los cierra. Ver
    # docs/decisions/0006-mecanismo-lectura-tiempo-real.md.
    realtime = RealtimeService(reactor_state=runtime.state, manager=manager)
    app.state.realtime_service = realtime
    runtime.acquisition.register_listener(realtime.publish_sample)
    runtime.state.register_listener(realtime.on_state_changed)

    await runtime.start()
    try:
        yield
    finally:
        await runtime.stop()


app = FastAPI(
    title="SSE - Sistema de Soporte a la Ensenanza RA-0",
    lifespan=lifespan,
)

API_PREFIX = "/api/v1"

# --- CSRF
# La cookie de sesion es SameSite=Lax, pero para el navegador cualquier otro
# sistema bajo unc.edu.ar es el mismo "site" y su POST la llevaria igual. Por
# eso todo request que modifica estado tiene que traer `X-Client-Ajax: 1`, el
# header que manda el SPA en cada request (convencion de `connect-cas2`).
# Una pagina de otro origen no puede agregarle un header propio a un request
# sin pasar por CORS, y aca CORS no esta habilitado.
CSRF_HEADER = "x-client-ajax"
CSRF_HEADER_VALUE = "1"
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
# El Single Logout: lo manda el servidor de CAS, que no conoce el header.
# Tampoco lo necesita: lo unico que puede hacer es cerrar una sesion, y para
# eso hay que conocer el ticket con el que se abrio.
CSRF_EXEMPT = frozenset({("POST", f"{API_PREFIX}/auth/validate")})


class RequireAjaxHeader:
    """Responde 403 a los requests que modifican estado sin `X-Client-Ajax: 1`.

    Middleware ASGI y no `@app.middleware("http")`: ese envuelve todas las
    respuestas (incluido el CSV en streaming) para un chequeo que solo mira
    los headers del request. Los WebSocket pasan de largo.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and self._rejects(scope):
            response = JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"detail": "Falta el header X-Client-Ajax"},
            )
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)

    @staticmethod
    def _rejects(scope: Scope) -> bool:
        method = scope["method"]
        path = scope["path"]
        return (
            method in UNSAFE_METHODS
            and (path == API_PREFIX or path.startswith(f"{API_PREFIX}/"))
            and (method, path) not in CSRF_EXEMPT
            and Headers(scope=scope).get(CSRF_HEADER) != CSRF_HEADER_VALUE
        )


app.add_middleware(RequireAjaxHeader)

# Reemplaza el handler por defecto de Starlette para que un WebSocket
# rechazado (p. ej. por falta de sesion) le entregue su codigo de cierre al
# cliente en vez de un 403 opaco. Ver core/exceptions.py.
app.add_exception_handler(WebSocketException, websocket_exception_handler)

# Sin sesion valida: 418 con el `code` que lee el SPA (`session_required` o
# `session_idle`). Lo lanza get_current_user(); ver core/exceptions.py.
app.add_exception_handler(SessionRequiredError, session_required_handler)

app.include_router(api_router, prefix=API_PREFIX)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/health/db")
def health_db(db: Annotated[Session, Depends(get_db)]) -> dict:
    """Chequeo de vida de la base y, de paso, de la dependency get_db():
    si la sesion no se inyecta o no se cierra bien, falla aca."""
    db.execute(text("select 1"))
    return {"status": "ok", "database": "reachable"}
