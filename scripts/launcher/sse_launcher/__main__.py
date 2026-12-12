"""Linea de comandos del lanzador.

    cd scripts/launcher
    python3 -m sse_launcher status                  # estado general y de cada servicio
    python3 -m sse_launcher status --detail         # ademas, el detalle tecnico
    python3 -m sse_launcher status --start-docker   # si Docker esta apagado, lo arranca
    python3 -m sse_launcher up                      # levanta el SSE (o completa lo que falte)
    python3 -m sse_launcher up --build              # ademas, reconstruye las imagenes
    python3 -m sse_launcher down                    # lo baja; nunca borra datos

Codigo de salida de `status`: 0 si se pudo consultar el estado, 1 si Docker
no esta disponible o la consulta fallo. De `up` y `down`: 0 si terminaron
bien, 1 si fallo un paso, 130 si se interrumpieron con Ctrl+C.
"""

from __future__ import annotations

import argparse
import sys
import textwrap
from collections.abc import Sequence

from .commands import SubprocessRunner
from .profiles import DEFAULT_PROFILE, PROFILES
from .requirements import start_docker
from .stack import Event, EventKind, Outcome, Stack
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


def print_event(event: Event) -> None:
    """Imprime el avance de `up` y `down`: cada paso, la salida de sus
    comandos a medida que sale y como termino."""
    if event.kind is EventKind.STARTED:
        print(f"\n==> {event.step.title}", flush=True)
    elif event.kind is EventKind.OUTPUT:
        print(f"    {event.text}", flush=True)
    elif event.kind is EventKind.DONE:
        print(f"  ✓ {event.text or 'Listo.'}", flush=True)
    else:
        print(_wrap(event.text, "  ✗ ", "    "), flush=True)


def _finish(outcome: Outcome, success: str) -> int:
    print()
    if outcome.ok:
        print(success)
        return 0
    assert outcome.error is not None and outcome.step is not None
    print(_wrap(outcome.error.message, f"Falló «{outcome.step.title}»: ", "  "))
    return 1


INTERRUPTED = (
    "Interrumpido: el SSE puede haber quedado a medias. "
    "`python3 -m sse_launcher up` completa lo que falte."
)


def cmd_up(args: argparse.Namespace) -> int:
    stack = Stack(PROFILES[args.profile], SubprocessRunner())
    try:
        outcome = stack.up(print_event, build=args.build)
    except KeyboardInterrupt:
        print("\n" + _wrap(INTERRUPTED, "", ""))
        return 130
    return _finish(outcome, f"SSE levantado: {outcome.url}")


def cmd_down(args: argparse.Namespace) -> int:
    stack = Stack(PROFILES[args.profile], SubprocessRunner())
    try:
        outcome = stack.down(print_event)
    except KeyboardInterrupt:
        print("\n" + _wrap(INTERRUPTED, "", ""))
        return 130
    return _finish(
        outcome, "SSE abajo. Las operaciones registradas y los demás datos se conservan."
    )


def _add_profile(parser: argparse.ArgumentParser, what: str) -> None:
    parser.add_argument(
        "--profile",
        choices=sorted(PROFILES),
        default=DEFAULT_PROFILE.key,
        help=f"stack a {what} (por defecto: {DEFAULT_PROFILE.key})",
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python3 -m sse_launcher",
        description="Lanzador del SSE (docs/decisions/0009-lanzador-del-sse.md).",
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="comando")

    status = commands.add_parser(
        "status", help="muestra el estado del SSE y de cada servicio"
    )
    _add_profile(status, "consultar")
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

    up = commands.add_parser(
        "up",
        help="levanta el SSE; si está a medias, completa lo que falta",
    )
    _add_profile(up, "levantar")
    up.add_argument(
        "--build",
        action="store_true",
        help="reconstruye las imágenes aunque no hayan cambiado sus dependencias",
    )
    up.set_defaults(func=cmd_up)

    down = commands.add_parser(
        "down", help="baja el SSE (docker compose down); nunca borra datos"
    )
    _add_profile(down, "bajar")
    down.set_defaults(func=cmd_down)

    args = parser.parse_args(argv)
    # Una terminal sin UTF-8 no puede mostrar las tildes ni la cruz: se
    # reemplazan en lugar de cortar la salida con un error.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
