"""Estado del stack: general y por servicio.

Se consulta cada vez, nunca se guarda (ver
docs/decisions/0009-lanzador-del-sse.md, seccion Estado). Sale de los
requisitos, de `docker compose ps --all --format json` y de una request HTTP
al frontend, que no tiene healthcheck.
"""

from __future__ import annotations

import enum
import json
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from .commands import REPO_ROOT, Runner
from .profiles import Profile, Service
from .requirements import Check, check_requirements, docker_unavailable

PS_TIMEOUT = 30.0
HTTP_TIMEOUT = 3.0

# Codigos con los que termina un contenedor que se detuvo a pedido, no por un
# error: 0, 143 (SIGTERM de `docker compose stop` o `down`; npm y Vite salen
# asi) y 137 (SIGKILL, si no termino dentro del plazo de stop).
NORMAL_EXIT_CODES = frozenset({0, 137, 143})


class StackState(enum.Enum):
    DOWN = "Abajo"
    STARTING = "Iniciando"
    UP = "Levantado"
    PARTIAL = "Parcial"
    ERROR = "Con errores"
    DOCKER_UNAVAILABLE = "Docker no disponible"
    UNKNOWN = "No se pudo consultar"
    """Docker responde, pero `docker compose ps` fallo (ver el detalle)."""

    @property
    def label(self) -> str:
        return self.value


class ServiceState(enum.Enum):
    STOPPED = "Detenido"
    STARTING = "Iniciando"
    RUNNING = "Funcionando"
    ERROR = "Con errores"
    UNKNOWN = "Sin datos"

    @property
    def label(self) -> str:
        return self.value


@dataclass(frozen=True)
class Container:
    """Lo que importa de una linea de `docker compose ps --format json`."""

    service: str
    state: str
    """created, running, restarting, paused, exited, dead o removing."""
    health: str = ""
    """Vacio si no tiene healthcheck; si no, starting, healthy o unhealthy."""
    exit_code: int = 0
    status: str = ""
    """El texto de Docker, p. ej. "Up 2 minutes (healthy)" o "Exited (1) 3 minutes ago"."""
    published_ports: tuple[int, ...] | None = None
    """Los puertos que tiene publicados en el host. None si Compose no lo
    informa."""


def parse_ps(output: str) -> list[Container]:
    """Lee la salida de `docker compose ps --format json`.

    Desde Compose 2.21 es un objeto JSON por linea; antes, un unico array.
    Sin contenedores la salida esta vacia.
    """
    text = output.strip()
    if not text:
        return []
    if text.startswith("["):
        rows = json.loads(text)
    else:
        rows = [json.loads(line) for line in text.splitlines() if line.strip()]
    containers = []
    for row in rows:
        if not isinstance(row, dict):
            raise TypeError(f"linea inesperada en docker compose ps: {row!r}")
        containers.append(
            Container(
                service=str(row.get("Service", "")),
                state=str(row.get("State", "")).lower(),
                health=str(row.get("Health", "") or "").lower(),
                exit_code=int(row.get("ExitCode") or 0),
                status=str(row.get("Status", "")),
                published_ports=_published_ports(row.get("Publishers")),
            )
        )
    return containers


def _published_ports(publishers: object) -> tuple[int, ...] | None:
    """Los PublishedPort distintos de 0 de "Publishers" (Compose informa 0
    para un puerto expuesto que no se publica)."""
    if publishers is None:
        return None
    if not isinstance(publishers, list):
        raise TypeError(f"Publishers inesperado en docker compose ps: {publishers!r}")
    ports = {
        int(entry.get("PublishedPort") or 0)
        for entry in publishers
        if isinstance(entry, dict)
    }
    ports.discard(0)
    return tuple(sorted(ports))


@dataclass(frozen=True)
class ServiceStatus:
    service: Service
    state: ServiceState
    detail: str = ""
    """Por que esta asi, para el "Ver detalle"."""

    @property
    def display_name(self) -> str:
        return self.service.display_name


@dataclass(frozen=True)
class StackStatus:
    profile: Profile
    state: StackState
    services: tuple[ServiceStatus, ...]
    url: str
    checks: tuple[Check, ...] = ()
    detail: str = ""
    """Salida de los comandos cuando la consulta fallo."""

    @property
    def failed_checks(self) -> tuple[Check, ...]:
        return tuple(check for check in self.checks if check.failed)


# Sin proxies: la URL es siempre de esta maquina, y con http_proxy definido
# (comun en redes institucionales) urllib mandaria la request al proxy.
_DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def http_responds(url: str, timeout: float = HTTP_TIMEOUT) -> bool:
    """True si el servidor contesta con algo que no sea un error 5xx."""
    try:
        with _DIRECT.open(url, timeout=timeout) as response:
            return response.status < 500
    except urllib.error.HTTPError as exc:
        with exc:
            return exc.code < 500
    except (OSError, ValueError):
        # OSError incluye URLError (conexion rechazada) y los timeouts.
        return False


def service_state(
    service: Service,
    container: Container | None,
    http_ok: Callable[[], bool],
) -> ServiceStatus:
    """Estado de un servicio a partir de su contenedor.

    Un servicio con healthcheck esta "Funcionando" solo cuando esta sano.
    `http_ok` se llama solo para un servicio con `http_check` que esta
    corriendo: mientras no responda, sigue "Iniciando" (Vite tarda unos
    segundos despues de arrancar el contenedor).
    """
    if container is None:
        return ServiceStatus(service, ServiceState.STOPPED, "No hay contenedor.")
    if container.state == "running":
        state, detail = _running_state(service, container, http_ok)
    else:
        state, detail = _not_running_state(container)
    return ServiceStatus(service, state, detail)


def _running_state(
    service: Service, container: Container, http_ok: Callable[[], bool]
) -> tuple[ServiceState, str]:
    status = container.status
    if container.health == "unhealthy":
        return ServiceState.ERROR, f"El chequeo de salud falla. {status}"
    if container.health == "starting":
        return ServiceState.STARTING, status
    if service.healthcheck and container.health != "healthy":
        # Un contenedor creado antes de que el servicio tuviera healthcheck:
        # "Levantar" lo recrea.
        return ServiceState.STARTING, f"{status}. Todavía no informa que está sano."
    if service.http_check and not http_ok():
        return ServiceState.STARTING, f"{status}. Todavía no responde por HTTP."
    return ServiceState.RUNNING, status


def _not_running_state(container: Container) -> tuple[ServiceState, str]:
    state, status = container.state, container.status
    normal_exit = container.exit_code in NORMAL_EXIT_CODES
    if container.health == "starting" and state in ("exited", "created"):
        # Al arrancar un contenedor, Docker marca el healthcheck como
        # "starting" un instante antes de pasar el State a "running".
        return ServiceState.STARTING, status
    if state == "restarting":
        if normal_exit:
            return ServiceState.STARTING, status
        return ServiceState.ERROR, f"Se reinicia después de fallar. {status}"
    if state == "dead" or (state == "exited" and not normal_exit):
        return (
            ServiceState.ERROR,
            f"Terminó con el código {container.exit_code}. {status}",
        )
    if state in ("exited", "created", "paused", "removing"):
        return ServiceState.STOPPED, status
    return ServiceState.UNKNOWN, f"Estado de Docker desconocido: {state!r}"


def overall_state(states: Iterable[ServiceState]) -> StackState:
    """Estado general a partir del de cada servicio.

    Un error manda sobre todo lo demas. "Iniciando" manda sobre "Parcial":
    mientras Compose levanta el stack hay servicios que todavia no arrancaron
    porque esperan a que otro este sano.

    Durante un `up` hay un instante en que las dependencias ya estan sanas y
    el servicio que las espera todavia no arranco: se ve "Parcial" por un
    segundo. Con `ps` no se distingue de un parcial real; quien levanta el
    stack sabe que esta levantando y espera a "Levantado".
    """
    states = list(states)
    if ServiceState.UNKNOWN in states:
        return StackState.UNKNOWN
    if ServiceState.ERROR in states:
        return StackState.ERROR
    if all(state is ServiceState.STOPPED for state in states):
        return StackState.DOWN
    if ServiceState.STARTING in states:
        return StackState.STARTING
    if all(state is ServiceState.RUNNING for state in states):
        return StackState.UP
    return StackState.PARTIAL


def _pick(containers: list[Container]) -> Container | None:
    """Uno por servicio; si hubiera varios, el que esta corriendo."""
    if not containers:
        return None
    running = [c for c in containers if c.state == "running"]
    return (running or containers)[0]


def get_status(
    profile: Profile,
    runner: Runner,
    *,
    root: Path = REPO_ROOT,
    http_probe: Callable[[str], bool] | None = None,
    checks: list[Check] | None = None,
) -> StackStatus:
    """Consulta el estado del stack del perfil. No modifica nada."""
    if http_probe is None:
        http_probe = http_responds
    if checks is None:
        checks = check_requirements(runner, root)
    url = profile.url(root)

    def without_data(state: StackState, detail: str = "") -> StackStatus:
        services = tuple(
            ServiceStatus(s, ServiceState.UNKNOWN) for s in profile.services
        )
        return StackStatus(profile, state, services, url, tuple(checks), detail)

    if docker_unavailable(checks):
        return without_data(StackState.DOCKER_UNAVAILABLE)

    ps = runner.run(
        profile.compose_command("ps", "--all", "--format", "json", root=root),
        timeout=PS_TIMEOUT,
    )
    if not ps.ok:
        return without_data(StackState.UNKNOWN, ps.detail())
    try:
        containers = parse_ps(ps.stdout)
    except (ValueError, TypeError) as exc:
        return without_data(StackState.UNKNOWN, f"{ps.detail()}\n\n{exc}")

    services = tuple(
        service_state(
            service,
            _pick([c for c in containers if c.service == service.name]),
            lambda: http_probe(url),
        )
        for service in profile.services
    )
    state = overall_state(s.state for s in services)
    return StackStatus(profile, state, services, url, tuple(checks))
