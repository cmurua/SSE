# Engine/SessionLocal + dependency get_db() para inyectar sesiones en los routers.
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config.settings import get_settings

settings = get_settings()
# pool_pre_ping descarta conexiones muertas antes de usarlas: en desarrollo
# el contenedor de Postgres se reinicia y las del pool quedan invalidas.
#
# Los timeouts convierten una base que no contesta en un error, en vez de un
# cuelgue de minutos esperando el timeout de TCP del sistema operativo.
# Verificado deteniendo el contenedor de Postgres: sin ellos, el ping del pool
# quedaba colgado sobre la conexion muerta hasta que la base volvia, y el
# reintento de las transiciones de SERMO y de las muestras nunca se activaba
# (ver docs/decisions/0006-mecanismo-lectura-tiempo-real.md).
#   connect_timeout: segundos para abrir una conexion nueva.
#   tcp_user_timeout: ms que un envio puede quedar sin confirmar antes de
#     dar la conexion por muerta (cubre las conexiones ya abiertas del pool).
_CONNECT_ARGS = {"connect_timeout": 5, "tcp_user_timeout": 5000}

engine = create_engine(settings.database_url, pool_pre_ping=True, connect_args=_CONNECT_ARGS)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

# Pool aparte para los procesos de fondo: la toma de datos y las transiciones
# de SERMO (app/composition.py). Con un solo pool, una rafaga de requests
# (muchos usuarios, descargas de CSV) lo agotaba y las muestras dejaban de
# guardarse hasta que se liberara. Cada proceso usa una conexion por vez:
# dos alcanzan, y el resto es margen para un INSERT que tarda.
background_engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=2,
    max_overflow=2,
    connect_args=_CONNECT_ARGS,
)
BackgroundSessionLocal = sessionmaker(bind=background_engine, autoflush=False, autocommit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
