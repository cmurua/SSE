# Composition root: crea la app FastAPI, registra routers de dominio,
# middleware de auditoria y CORS. Cada dominio expone su propio router;
# este archivo solo ensambla, no contiene logica de negocio.
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, WebSocketException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.v1.router import api_router
from app.composition import build_reactor_runtime
from app.config.logging import configure_logging
from app.config.settings import get_settings
from app.core.exceptions import websocket_exception_handler
from app.db.session import get_db
from app.domains.auth.cas import TICKET_QUERY_PARAM
from app.domains.reactor_state.router import publish_state_changed
from app.domains.realtime.service import RealtimeService
from app.websocket.dependencies import ACCESS_TOKEN_QUERY_PARAM
from app.websocket.manager import manager

settings = get_settings()
configure_logging(
    settings.log_level, redact_query_params=[ACCESS_TOKEN_QUERY_PARAM, TICKET_QUERY_PARAM]
)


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

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Reemplaza el handler por defecto de Starlette para que un WebSocket
# rechazado (p. ej. por token invalido) le entregue su codigo de cierre al
# cliente en vez de un 403 opaco. Ver core/exceptions.py.
app.add_exception_handler(WebSocketException, websocket_exception_handler)

app.include_router(api_router, prefix="/api/v1")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/health/db")
def health_db(db: Annotated[Session, Depends(get_db)]) -> dict:
    """Chequeo de vida de la base y, de paso, de la dependency get_db():
    si la sesion no se inyecta o no se cierra bien, falla aca."""
    db.execute(text("select 1"))
    return {"status": "ok", "database": "reachable"}
