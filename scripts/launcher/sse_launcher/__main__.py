"""Linea de comandos del lanzador.

    cd scripts/launcher
    python3 -m sse_launcher status                  # estado general y de cada servicio
    python3 -m sse_launcher status --detail         # ademas, el detalle tecnico
    python3 -m sse_launcher status --start-docker   # si Docker esta apagado, lo arranca

Codigo de salida de `status`: 0 si se pudo consultar el estado, 1 si Docker
no esta disponible o la consulta fallo.
"""

from __future__ import annotations

import argparse
import sys
import textwrap
from collections.abc import Sequence

from .commands import SubprocessRunner
from .profiles import DEFAULT_PROFILE, PROFILES
from .requirements import start_docker
from .status import StackState, StackStatus, get_status

WIDTH = 78


def _indent(text: str, prefix: str = "      ") -> str:
    return textwrap.indent(text, prefix)


def _wrap(text: str, first: str, rest: str) -> str:
    return textwrap.fill(text, WIDTH, initial_indent=first, subsequent_indent=rest)


def format_status(status: StackStatus, *, detail: bool = False) -> str:
    """Texto que imprime `status`."""
    lines = [f"SSE ({status.profile.name.lower()}): {status.state.label}"]
    if status.state is StackState.UP:
        lines.append(f"  {status.url}")

    if status.failed_checks:
        lines.append("")
        for check in status.failed_checks:
            lines.append(_wrap(check.message, "  ✗ ", "    "))
            if detail and check.detail:
                lines.append(_indent(check.detail))

    if status.state not in (StackState.DOCKER_UNAVAILABLE, StackState.UNKNOWN):
        lines.append("")
        width = max(len(s.display_name) for s in status.services)
        for service in status.services:
            lines.append(f"  {service.display_name:<{width}}  {service.state.label}")
            if detail and service.detail:
                lines.append(_indent(service.detail, "    "))
    elif status.state is StackState.UNKNOWN:
        lines.append("")
        lines.append("  No se pudo consultar el estado de los servicios.")
        if detail and status.detail:
            lines.append(_indent(status.detail))
        elif status.detail:
            lines.append("  Para ver el error: python3 -m sse_launcher status --detail")
    return "\n".join(lines)


def cmd_status(args: argparse.Namespace) -> int:
    runner = SubprocessRunner()
    profile = PROFILES[args.profile]
    if args.start_docker:
        started = start_docker(runner)
        print(started.message)
        if args.detail and started.detail:
            print(_indent(started.detail, "  "))
        print()
    status = get_status(profile, runner)
    print(format_status(status, detail=args.detail))
    if status.state in (StackState.DOCKER_UNAVAILABLE, StackState.UNKNOWN):
        return 1
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python3 -m sse_launcher",
        description="Lanzador del SSE (docs/decisions/0009-lanzador-del-sse.md).",
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="comando")

    status = commands.add_parser(
        "status", help="muestra el estado del SSE y de cada servicio"
    )
    status.add_argument(
        "--profile",
        choices=sorted(PROFILES),
        default=DEFAULT_PROFILE.key,
        help=f"stack a consultar (por defecto: {DEFAULT_PROFILE.key})",
    )
    status.add_argument(
        "--detail",
        action="store_true",
        help="muestra el detalle técnico de cada estado",
    )
    status.add_argument(
        "--start-docker",
        action="store_true",
        help="si Docker está apagado, lo arranca antes de consultar (puede pedir la contraseña)",
    )
    status.set_defaults(func=cmd_status)

    args = parser.parse_args(argv)
    # Una terminal sin UTF-8 no puede mostrar las tildes ni la cruz: se
    # reemplazan en lugar de cortar la salida con un error.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
