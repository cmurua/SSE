"""Requisitos para levantar el SSE y arranque de Docker si esta apagado.

Cada requisito tiene un mensaje simple, para alguien que no sabe de Docker, y
un detalle tecnico aparte (el comando y su salida), para el "Ver detalle".

El lanzador no agrega al usuario al grupo `docker`: es un permiso equivalente
a root que tiene que dar quien administra la maquina (ver
docs/decisions/0009-lanzador-del-sse.md, seccion Docker apagado).
"""

from __future__ import annotations

import enum
import getpass
import grp
import os
import pwd
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .commands import REPO_ROOT, CommandResult, Runner

# Claves de los requisitos, en el orden en que se revisan.
DOCKER_INSTALLED = "docker-instalado"
COMPOSE_V2 = "compose-v2"
DOCKER_DAEMON = "daemon-docker"
DOCKER_PERMISSION = "permiso-docker"
ENV_EXAMPLES = "env-examples"

# Sin estos no hay Docker que consultar: el estado es "Docker no disponible".
DOCKER_CHECKS = (DOCKER_INSTALLED, COMPOSE_V2, DOCKER_DAEMON, DOCKER_PERMISSION)

# Los .env.example de los que "Levantar" crea los .env.
ENV_EXAMPLE_FILES = (
    ".env.example",
    "apps/backend/.env.example",
    "apps/frontend/.env.example",
)

# Tiempo maximo de una consulta a Docker. Un daemon colgado cuenta como que no
# responde.
DOCKER_QUERY_TIMEOUT = 15.0

DOCKER_START_TIMEOUT = 60.0
DOCKER_START_POLL = 2.0
# Lo que puede tardar alguien en escribir la contrasena en la ventana de pkexec.
PASSWORD_TIMEOUT = 300.0

# Contexto de Docker que crea Docker Desktop para Linux.
DOCKER_DESKTOP_CONTEXT = "desktop-linux"

DOCKER_MISSING_MESSAGE = (
    "Docker no está instalado. Instálelo siguiendo "
    "https://docs.docker.com/engine/install/ y vuelva a abrir el lanzador."
)

# Codigos de salida de pkexec (man pkexec).
PKEXEC_DISMISSED = 126
PKEXEC_NOT_AUTHORIZED = 127


@dataclass(frozen=True)
class Check:
    key: str
    title: str
    ok: bool | None
    """None: no se pudo comprobar porque fallo un requisito anterior."""
    message: str = ""
    """Que pasa y que hacer, en palabras simples. Solo si fallo."""
    detail: str = ""
    """Detalle tecnico: comando, salida, codigo de error."""

    @property
    def failed(self) -> bool:
        return self.ok is False


class GroupState(enum.Enum):
    ACTIVE = "activo"
    """El usuario esta en el grupo docker en esta sesion."""
    PENDING_LOGIN = "pendiente"
    """Lo agregaron al grupo, pero falta cerrar la sesion y volver a entrar."""
    ABSENT = "ausente"
    """No esta en el grupo."""
    NO_GROUP = "sin-grupo"
    """La maquina no tiene grupo docker (p. ej. Docker Desktop o rootless)."""


def current_user() -> str | None:
    """Nombre del usuario, o None si el uid no tiene entrada en passwd."""
    try:
        return getpass.getuser()
    except (KeyError, OSError):
        return None


def docker_group_state() -> GroupState:
    try:
        group = grp.getgrnam("docker")
    except KeyError:
        return GroupState.NO_GROUP
    if group.gr_gid in os.getgroups():
        return GroupState.ACTIVE
    user = current_user()
    if user is None:
        return GroupState.ABSENT
    try:
        primary_gid = pwd.getpwnam(user).pw_gid
    except KeyError:
        primary_gid = None
    if user in group.gr_mem or primary_gid == group.gr_gid:
        return GroupState.PENDING_LOGIN
    return GroupState.ABSENT


def permission_message(
    group_state: GroupState, lead: str = "Su usuario no tiene permiso para usar Docker."
) -> str:
    if group_state is GroupState.PENDING_LOGIN:
        return (
            f"{lead} Ya lo agregaron al grupo docker, pero el cambio se aplica "
            "recién al cerrar la sesión y volver a entrar."
        )
    if group_state is GroupState.ABSENT:
        return (
            f"{lead} Quien administre la máquina tiene que agregarlo al grupo docker "
            f"con `sudo usermod -aG docker {current_user() or '$USER'}`; después, cierre la "
            "sesión y vuelva a entrar."
        )
    return f"{lead} Pídale a quien administre la máquina que revise el acceso a Docker."


class DaemonState(enum.Enum):
    OK = "ok"
    NO_PERMISSION = "sin-permiso"
    NOT_RESPONDING = "no-responde"


def probe_daemon(runner: Runner) -> tuple[DaemonState, CommandResult]:
    """Pregunta la version del servidor: responde solo si el daemon esta andando.

    Sin permiso sobre el socket, Docker dice "permission denied" y no hay forma
    de saber si el daemon esta andando.
    """
    result = runner.run(
        ["docker", "version", "--format", "{{.Server.Version}}"],
        timeout=DOCKER_QUERY_TIMEOUT,
    )
    if result.ok:
        return DaemonState.OK, result
    if "permission denied" in result.stderr.lower():
        return DaemonState.NO_PERMISSION, result
    return DaemonState.NOT_RESPONDING, result


def _compose_major(version: str) -> int | None:
    match = re.match(r"v?(\d+)\.", version.strip())
    return int(match.group(1)) if match else None


def check_requirements(
    runner: Runner,
    root: Path = REPO_ROOT,
    group_state: Callable[[], GroupState] = docker_group_state,
) -> list[Check]:
    """Revisa los requisitos en orden. Ninguno crea ni modifica nada."""
    checks: list[Check] = []
    daemon_title = "Docker funcionando"
    permission_title = "Permiso para usar Docker"

    docker_path = runner.which("docker")
    if docker_path is None:
        checks += [
            Check(
                DOCKER_INSTALLED,
                "Docker instalado",
                False,
                DOCKER_MISSING_MESSAGE,
                "No se encontró el programa `docker` en el PATH.",
            ),
            Check(COMPOSE_V2, "Docker Compose v2", None),
            Check(DOCKER_DAEMON, daemon_title, None),
            Check(DOCKER_PERMISSION, permission_title, None),
        ]
    else:
        checks.append(
            Check(DOCKER_INSTALLED, "Docker instalado", True, detail=docker_path)
        )

        compose = runner.run(
            ["docker", "compose", "version", "--short"], timeout=DOCKER_QUERY_TIMEOUT
        )
        major = _compose_major(compose.stdout) if compose.ok else None
        if major is None or major < 2:
            checks.append(
                Check(
                    COMPOSE_V2,
                    "Docker Compose v2",
                    False,
                    "Falta Docker Compose v2 (el comando `docker compose`). Instale el "
                    "paquete docker-compose-plugin (docker-compose-v2 en Ubuntu).",
                    compose.detail(),
                )
            )
        else:
            checks.append(
                Check(COMPOSE_V2, "Docker Compose v2", True, detail=compose.detail())
            )

        daemon, result = probe_daemon(runner)
        if daemon is DaemonState.NO_PERMISSION:
            # Sin permiso no se puede saber si el daemon responde.
            checks += [
                Check(DOCKER_DAEMON, daemon_title, None),
                Check(
                    DOCKER_PERMISSION,
                    permission_title,
                    False,
                    permission_message(group_state()),
                    result.detail(),
                ),
            ]
        elif daemon is DaemonState.NOT_RESPONDING:
            checks += [
                Check(
                    DOCKER_DAEMON,
                    daemon_title,
                    False,
                    "Docker está apagado o no responde.",
                    result.detail(),
                ),
                Check(DOCKER_PERMISSION, permission_title, None),
            ]
        else:
            checks += [
                Check(DOCKER_DAEMON, daemon_title, True, detail=result.detail()),
                Check(DOCKER_PERMISSION, permission_title, True),
            ]

    missing = [name for name in ENV_EXAMPLE_FILES if not (root / name).is_file()]
    env_title = "Archivos de configuración de ejemplo"
    if missing:
        checks.append(
            Check(
                ENV_EXAMPLES,
                env_title,
                False,
                "A la copia del SSE le faltan archivos de configuración de ejemplo. "
                "Vuelva a descargarla.",
                f"Faltan en {root}:\n" + "\n".join(f"  {name}" for name in missing),
            )
        )
    else:
        checks.append(Check(ENV_EXAMPLES, env_title, True))
    return checks


def docker_unavailable(checks: list[Check]) -> bool:
    return any(check.failed for check in checks if check.key in DOCKER_CHECKS)


@dataclass(frozen=True)
class StartResult:
    ok: bool
    message: str
    detail: str = ""


def _uses_docker_desktop(runner: Runner) -> tuple[bool, list[CommandResult]]:
    """Si hay que arrancar Docker Desktop en lugar de Docker Engine.

    Docker Desktop instala una unidad de systemd del usuario. Puede estar
    instalado junto a Docker Engine: entonces manda el contexto activo, que es
    el que va a usar `docker`.
    """
    unit = runner.run(
        ["systemctl", "--user", "cat", "docker-desktop.service"], timeout=10
    )
    if not unit.ok:
        return False, [unit]
    context = runner.run(["docker", "context", "show"], timeout=DOCKER_QUERY_TIMEOUT)
    if not context.ok:
        return True, [unit, context]
    return context.stdout.strip() == DOCKER_DESKTOP_CONTEXT, [unit, context]


def start_docker(
    runner: Runner,
    *,
    timeout: float = DOCKER_START_TIMEOUT,
    poll: float = DOCKER_START_POLL,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    group_state: Callable[[], GroupState] = docker_group_state,
) -> StartResult:
    """Arranca Docker si no responde y espera hasta `timeout` segundos.

    Docker Desktop tiene una unidad de systemd del usuario y no pide
    contrasena. Docker Engine se arranca con pkexec, que la pide en una
    ventana del sistema.
    """
    if runner.which("docker") is None:
        return StartResult(
            False,
            DOCKER_MISSING_MESSAGE,
            "No se encontró el programa `docker` en el PATH.",
        )
    details: list[str] = []
    state, result = probe_daemon(runner)
    details.append(result.detail())
    if state is DaemonState.OK:
        return StartResult(True, "Docker ya estaba funcionando.", result.detail())
    if state is DaemonState.NO_PERMISSION:
        return StartResult(False, permission_message(group_state()), result.detail())

    desktop, queries = _uses_docker_desktop(runner)
    if desktop:
        command = ["systemctl", "--user", "start", "docker-desktop"]
    elif runner.which("pkexec") is not None:
        command = ["pkexec", "systemctl", "start", "docker"]
    else:
        details += [q.detail() for q in queries] + ["No se encontró pkexec."]
        return StartResult(
            False,
            "No se puede arrancar Docker desde el lanzador. Arránquelo desde una "
            "terminal con `sudo systemctl start docker` y vuelva a intentar.",
            "\n\n".join(details),
        )

    started = runner.run(command, timeout=PASSWORD_TIMEOUT)
    details.append(started.detail())
    if not started.ok:
        uses_pkexec = command[0] == "pkexec"
        if uses_pkexec and started.returncode == PKEXEC_DISMISSED:
            message = "Se canceló el ingreso de la contraseña: Docker sigue apagado."
        elif uses_pkexec and started.returncode == PKEXEC_NOT_AUTHORIZED:
            message = (
                "No se pudo obtener permiso para arrancar Docker: la contraseña no "
                "fue correcta o su usuario no puede administrar la máquina."
            )
        else:
            message = "No se pudo arrancar Docker."
        return StartResult(False, message, "\n\n".join(details))

    deadline = clock() + timeout
    while True:
        state, result = probe_daemon(runner)
        if state is DaemonState.OK:
            details.append(result.detail())
            return StartResult(True, "Docker arrancó.", "\n\n".join(details))
        if state is DaemonState.NO_PERMISSION:
            details.append(result.detail())
            message = permission_message(
                group_state(),
                lead="Docker arrancó, pero su usuario no tiene permiso para usarlo.",
            )
            return StartResult(False, message, "\n\n".join(details))
        if clock() >= deadline:
            details.append(result.detail())
            return StartResult(
                False, f"Docker no respondió en {timeout:g} s.", "\n\n".join(details)
            )
        sleep(poll)
