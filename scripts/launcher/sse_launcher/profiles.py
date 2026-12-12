"""Perfiles: que stack de Compose levanta el lanzador y como se lo muestra.

Hoy existe solo "desarrollo". El de produccion se suma cuando existan sus
imagenes, sin FPGA simulada (ver docs/decisions/0009-lanzador-del-sse.md,
seccion Perfiles).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .commands import REPO_ROOT

# .env de la raiz y su ejemplo. El ejemplo se usa solo para resolver las
# variables del Compose en un clon recien hecho: consultar el estado nunca
# crea ni modifica un .env.
ROOT_ENV = ".env"
ROOT_ENV_EXAMPLE = ".env.example"


@dataclass(frozen=True)
class Service:
    name: str
    """Nombre del servicio en el archivo de Compose."""
    display_name: str
    """Nombre para mostrar a alguien que no sabe de Docker."""
    healthcheck: bool = False
    """Tiene healthcheck en el Compose: tiene que estar sano para "Levantado"."""
    http_check: bool = False
    """Sin healthcheck en el Compose: se confirma que responde con una request
    HTTP a la URL del perfil (el frontend)."""
    port_var: str = ""
    """Variable del .env de la raiz con el puerto que publica en el host."""
    default_port: int = 0
    """El puerto si la variable no esta definida (el default del Compose)."""
    port_note: str = ""
    """Que mas hay que cambiar si se cambia el puerto."""


@dataclass(frozen=True)
class Profile:
    key: str
    name: str
    compose_file: str
    project: str
    services: tuple[Service, ...]
    simulated_fpga: bool
    """Si tiene reactor simulado (tarea 9.5). Nunca en produccion."""
    frontend_port_var: str = "FRONTEND_PORT"
    default_frontend_port: int = 5173

    def env_file(self, root: Path = REPO_ROOT) -> Path | None:
        """El .env de la raiz o, si todavia no existe, su .env.example."""
        for name in (ROOT_ENV, ROOT_ENV_EXAMPLE):
            path = root / name
            if path.is_file():
                return path
        return None

    def compose_command(self, *args: str, root: Path = REPO_ROOT) -> list[str]:
        """`docker compose` con el proyecto y el archivo fijados por el perfil.

        No depende de COMPOSE_PROJECT_NAME: si alguien lo cambia en su .env, el
        lanzador sigue viendo el mismo stack. Las rutas son relativas a la raiz
        del repo, desde donde se ejecuta todo.

        El proyecto va en `-p` y tambien en COMPOSE_PROJECT_NAME (con `env`,
        sin shell): Compose 2.34 respeta `-p` en `up`, `build` y `exec`, pero en
        `ps` y `down` le gana el COMPOSE_PROJECT_NAME del .env. Con un .env que
        nombre otro proyecto, `down` bajaba ese otro stack. La variable del
        entorno le gana al .env en todos los comandos.
        """
        command = [
            "env",
            f"COMPOSE_PROJECT_NAME={self.project}",
            "docker",
            "compose",
            "-p",
            self.project,
            "-f",
            self.compose_file,
        ]
        env = self.env_file(root)
        if env is not None:
            command += ["--env-file", env.name]
        return command + list(args)

    def env_values(self, root: Path = REPO_ROOT) -> dict[str, str]:
        """Las variables del .env de la raiz (o de su ejemplo)."""
        env = self.env_file(root)
        return read_env_file(env) if env is not None else {}

    def url(self, root: Path = REPO_ROOT) -> str:
        """URL del SSE en el navegador, con el FRONTEND_PORT del .env."""
        port = self.env_values(root).get(self.frontend_port_var, "")
        if not port.isdigit():
            port = str(self.default_frontend_port)
        return f"http://localhost:{port}"

    def published_port(self, service: Service, root: Path = REPO_ROOT) -> int:
        """Puerto del servicio en el host, con la variable del .env."""
        port = self.env_values(root).get(service.port_var, "")
        return int(port) if port.isdigit() else service.default_port

    def service(self, name: str) -> Service:
        for service in self.services:
            if service.name == name:
                return service
        raise KeyError(name)


def read_env_file(path: Path) -> dict[str, str]:
    """Lee un .env con las reglas que usa Compose para los casos del repo.

    `CLAVE=valor`, lineas en blanco y comentarios con `#`; comillas simples o
    dobles alrededor del valor y comentarios al final de un valor sin
    comillas (` # ...`). Si no se puede leer, devuelve un diccionario vacio:
    el estado se sigue consultando y el error lo informa Compose.
    """
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    values: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        else:
            value = value.split(" #", 1)[0].rstrip()
        values[key] = value
    return values


DEVELOPMENT = Profile(
    key="desarrollo",
    name="Desarrollo",
    compose_file="docker-compose.yml",
    project="sse-ra0",
    services=(
        Service(
            "db",
            "Base de datos",
            healthcheck=True,
            port_var="POSTGRES_PORT",
            default_port=5432,
        ),
        Service(
            "mqtt",
            "Broker MQTT",
            healthcheck=True,
            port_var="MQTT_PORT",
            default_port=1883,
        ),
        Service(
            "cas-mock",
            "Login simulado (CAS)",
            port_var="CAS_MOCK_PORT",
            default_port=8081,
            port_note="Cambie también el puerto de CAS_URL en apps/backend/.env.",
        ),
        Service(
            "backend",
            "Servidor (backend)",
            healthcheck=True,
            port_var="BACKEND_PORT",
            default_port=8000,
        ),
        Service(
            "frontend",
            "Interfaz web (frontend)",
            http_check=True,
            port_var="FRONTEND_PORT",
            default_port=5173,
            port_note="Cambie también el puerto de CAS_SERVICE_URL en apps/backend/.env.",
        ),
    ),
    simulated_fpga=True,
)

PROFILES: dict[str, Profile] = {DEVELOPMENT.key: DEVELOPMENT}
DEFAULT_PROFILE = DEVELOPMENT
