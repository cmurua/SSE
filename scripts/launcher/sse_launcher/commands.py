"""Ejecucion de comandos externos detras de una interfaz.

Todo lo que el lanzador le pide al sistema (docker, systemctl, pkexec) pasa
por un `Runner`. Asi el nucleo se testea con un runner falso, sin Docker.

`SubprocessRunner` ejecuta siempre desde la raiz del repo, sin importar desde
donde se abra el lanzador, y con los argumentos como lista: nunca a traves de
un shell.

`run` espera a que el comando termine y devuelve su salida. `stream` entrega
ademas cada linea a medida que sale, para mostrar el avance de los comandos
largos (construir las imagenes, levantar los contenedores, migrar).
"""

from __future__ import annotations

import os
import shlex
import shutil
import signal
import subprocess
import threading
from collections.abc import Callable, Sequence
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

    def stream(
        self,
        args: Sequence[str],
        on_line: Callable[[str], None],
        *,
        timeout: float | None = None,
    ) -> CommandResult:
        """Como `run`, pero llama a `on_line` con cada linea de salida, sin el
        salto de linea, apenas sale.

        La salida de error va mezclada con la normal, en el orden en que sale
        (Compose informa el avance por la salida de error), y queda toda en
        `stdout` del resultado. `on_line` se llama desde el mismo hilo que
        llamo a `stream`.
        """
        ...

    def which(self, program: str) -> str | None:
        """Ruta del programa si esta en el PATH."""
        ...


STOP_GRACE = 5.0
"""Segundos que tiene un comando para terminar antes de matarlo."""


def _stop_group(proc: subprocess.Popen[str]) -> None:
    """Detiene el comando y sus hijos: primero les pide que terminen."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            return
        try:
            proc.wait(timeout=STOP_GRACE)
            return
        except subprocess.TimeoutExpired:
            continue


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

    def stream(
        self,
        args: Sequence[str],
        on_line: Callable[[str], None],
        *,
        timeout: float | None = None,
    ) -> CommandResult:
        argv = tuple(args)
        try:
            # Sin entrada: un comando que pregunte algo falla en lugar de
            # quedarse esperando una respuesta que nadie va a escribir. En su
            # propio grupo de procesos: `docker compose` corre como hijo de
            # `docker`, y para cortarlo hay que detener a los dos.
            proc = subprocess.Popen(
                list(argv),
                cwd=self.cwd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                start_new_session=True,
            )
        except FileNotFoundError as exc:
            return CommandResult(argv, NOT_FOUND, "", str(exc))

        # El tiempo maximo lo controla un timer: asi las lineas se leen y se
        # entregan en este mismo hilo.
        timed_out = threading.Event()

        def expire() -> None:
            timed_out.set()
            _stop_group(proc)

        timer = threading.Timer(timeout, expire) if timeout is not None else None
        lines: list[str] = []
        try:
            if timer is not None:
                timer.start()
            assert proc.stdout is not None
            with proc.stdout:
                for line in proc.stdout:
                    lines.append(line)
                    on_line(line.rstrip("\n"))
            returncode = proc.wait()
        finally:
            if timer is not None:
                timer.cancel()
            if proc.poll() is None:
                # on_line fallo o se interrumpio con Ctrl+C: el comando no
                # queda corriendo solo.
                _stop_group(proc)
        output = "".join(lines)
        if timed_out.is_set():
            return CommandResult(
                argv, TIMED_OUT, output, f"No terminó en {timeout:g} s."
            )
        return CommandResult(argv, returncode, output, "")

    def which(self, program: str) -> str | None:
        return shutil.which(program)
