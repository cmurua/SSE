"""Ejecucion de comandos externos detras de una interfaz.

Todo lo que el lanzador le pide al sistema (docker, systemctl, pkexec) pasa
por un `Runner`. Asi el nucleo se testea con un runner falso, sin Docker.

`SubprocessRunner` ejecuta siempre desde la raiz del repo, sin importar desde
donde se abra el lanzador, y con los argumentos como lista: nunca a traves de
un shell.
"""

from __future__ import annotations

import shlex
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

# scripts/launcher/sse_launcher/commands.py -> raiz del repo.
REPO_ROOT = Path(__file__).resolve().parents[3]

# Codigos de salida que devuelve el runner cuando el comando no llego a
# terminar por su cuenta (los mismos que usa un shell).
NOT_FOUND = 127
TIMED_OUT = 124


@dataclass(frozen=True)
class CommandResult:
    """Resultado de un comando: lo que hace falta para decidir y para el detalle."""

    args: tuple[str, ...]
    returncode: int
    stdout: str = ""
    stderr: str = ""

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    def detail(self) -> str:
        """Texto para el "Ver detalle": el comando, su codigo y su salida."""
        lines = [f"$ {shlex.join(self.args)}", f"(código de salida {self.returncode})"]
        for stream in (self.stdout, self.stderr):
            if stream.strip():
                lines.append(stream.rstrip())
        return "\n".join(lines)


class Runner(Protocol):
    def run(
        self, args: Sequence[str], *, timeout: float | None = None
    ) -> CommandResult:
        """Ejecuta `args` y espera a que termine. Nunca lanza por un codigo distinto de 0."""
        ...

    def which(self, program: str) -> str | None:
        """Ruta del programa si esta en el PATH."""
        ...


def _text(output: str | bytes | None) -> str:
    if output is None:
        return ""
    if isinstance(output, bytes):
        return output.decode("utf-8", errors="replace")
    return output


class SubprocessRunner:
    """Runner real: subprocess, desde la raiz del repo."""

    def __init__(self, cwd: Path = REPO_ROOT) -> None:
        self.cwd = cwd

    def run(
        self, args: Sequence[str], *, timeout: float | None = None
    ) -> CommandResult:
        argv = tuple(args)
        try:
            proc = subprocess.run(
                list(argv),
                cwd=self.cwd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
        except FileNotFoundError as exc:
            return CommandResult(argv, NOT_FOUND, "", str(exc))
        except subprocess.TimeoutExpired as exc:
            stderr = _text(exc.stderr).rstrip()
            stderr += f"\nNo terminó en {timeout:g} s."
            return CommandResult(
                argv, TIMED_OUT, _text(exc.stdout), stderr.lstrip("\n")
            )
        return CommandResult(argv, proc.returncode, proc.stdout, proc.stderr)

    def which(self, program: str) -> str | None:
        return shutil.which(program)
