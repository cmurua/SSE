# Imagen del CAS simulado (tarea 1.6). SOLO DESARROLLO: entrega tickets sin
# contrasena, asi que nunca tiene que formar parte de un despliegue.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Mismo esquema que infra/docker/backend.Dockerfile: las dependencias en una
# capa propia, con un paquete stub para que resuelva el install editable. Se
# instalan las de desarrollo para poder correr los tests en el contenedor, con
# las versiones de requirements.lock.
COPY pyproject.toml requirements.lock ./
RUN mkdir -p cas_mock \
    && touch cas_mock/__init__.py \
    && pip install --no-cache-dir -c requirements.lock -e ".[dev]"

COPY . .

EXPOSE 8081

# El puerto interno es fijo: el backend lo alcanza como http://cas-mock:8081
# (CAS_INTERNAL_URL). CAS_MOCK_PORT solo cambia el puerto publicado.
CMD ["uvicorn", "cas_mock.main:app", "--host", "0.0.0.0", "--port", "8081"]
