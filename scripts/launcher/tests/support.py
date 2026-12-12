"""Runner falso y datos compartidos por los tests del lanzador."""

from __future__ import annotations

import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

from sse_launcher.commands import CommandResult
from sse_launcher.requirements import ENV_EXAMPLE_FILES

FIXTURES = Path(__file__).parent / "fixtures"

DOCKER_VERSION = ("docker", "version", "--format", "{{.Server.Version}}")
COMPOSE_VERSION = ("docker", "compose", "version", "--short")
COMPOSE_PS = (
    "env",
    "COMPOSE_PROJECT_NAME=sse-ra0",
    "docker",
    "compose",
    "-p",
    "sse-ra0",
)

DAEMON_DOWN = (
    "failed to connect to the docker API at unix:///var/run/docker.sock; check if the "
    "path is correct and if the daemon is running: dial unix /var/run/docker.sock: "
    "connect: no such file or directory\n"
)
PERMISSION_DENIED = (
    "permission denied while trying to connect to the docker API at "
    "unix:///var/run/docker.sock\n"
)


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class FakeRunner:
    """Responde segun el prefijo mas largo de los argumentos.

    Una respuesta puede ser una lista: se consumen en orden y la ultima se
    repite. Un prefijo sin respuesta falla con el codigo 127, como un
    programa que no existe.
    """

    def __init__(
        self,
        responses: dict[tuple[str, ...], object] | None = None,
        programs: dict[str, str] | None = None,
    ) -> None:
        self.responses = dict(responses or {})
        self.programs = dict(programs or {})
        self.calls: list[tuple[str, ...]] = []

    def run(
        self, args: Sequence[str], *, timeout: float | None = None
    ) -> CommandResult:
        argv = tuple(args)
        self.calls.append(argv)
        prefixes = [p for p in self.responses if argv[: len(p)] == p]
        if not prefixes:
            return CommandResult(argv, 127, "", f"{argv[0]}: no encontrado")
        prefix = max(prefixes, key=len)
        response = self.responses[prefix]
        if isinstance(response, list):
            response = response.pop(0) if len(response) > 1 else response[0]
        returncode, stdout, stderr = response
        return CommandResult(argv, returncode, stdout, stderr)

    def stream(
        self,
        args: Sequence[str],
        on_line: Callable[[str], None],
        *,
        timeout: float | None = None,
    ) -> CommandResult:
        """Como `run`, y entrega las lineas de stdout de la respuesta."""
        result = self.run(args, timeout=timeout)
        for line in result.stdout.splitlines():
            on_line(line)
        return result

    def which(self, program: str) -> str | None:
        return self.programs.get(program)

    def called(self, prefix: tuple[str, ...]) -> bool:
        return any(call[: len(prefix)] == prefix for call in self.calls)


def docker_runner(
    ps_output: str = "",
    *,
    compose: object = (0, "2.34.0\n", ""),
    daemon: object = (0, "29.1.3\n", ""),
    ps: object | None = None,
) -> FakeRunner:
    """Runner con Docker instalado; por defecto, Compose v2 y el daemon respondiendo."""
    responses: dict[tuple[str, ...], object] = {
        COMPOSE_VERSION: compose,
        DOCKER_VERSION: daemon,
        COMPOSE_PS: ps if ps is not None else (0, ps_output, ""),
    }
    return FakeRunner(responses, {"docker": "/usr/bin/docker"})


class RepoDir:
    """Copia minima de la raiz del repo en un directorio temporal."""

    def __init__(
        self,
        *,
        examples: Sequence[str] = ENV_EXAMPLE_FILES,
        env: str | None = None,
        env_example: str = "FRONTEND_PORT=5173\n",
        git: bool = False,
    ) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name)
        if git:
            # Ahi guarda levantar la huella de las imagenes.
            (self.path / ".git").mkdir()
        for name in examples:
            target = self.path / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(
                env_example if name == ".env.example" else "X=1\n", encoding="utf-8"
            )
        if env is not None:
            (self.path / ".env").write_text(env, encoding="utf-8")

    def cleanup(self) -> None:
        self._tmp.cleanup()
