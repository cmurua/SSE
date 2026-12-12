"""Linea de comandos del lanzador.

    cd scripts/launcher
    python3 -m sse_launcher status                  # estado general y de cada servicio
    python3 -m sse_launcher status --detail         # ademas, el detalle tecnico
    python3 -m sse_launcher status --start-docker   # si Docker esta apagado, lo arranca
    python3 -m sse_launcher up                      # levanta el SSE (o completa lo que falte)
    python3 -m sse_launcher up --build              # ademas, reconstruye las imagenes
    python3 -m sse_launcher down                    # lo baja; nunca borra datos

Reactor simulado, solo en el perfil de desarrollo:

    python3 -m sse_launcher fpga start [--name ...] [--operator ...]
    python3 -m sse_launcher fpga stop
    python3 -m sse_launcher fpga status [--detail]

Codigo de salida de `status` y `fpga status`: 0 si se pudo consultar el
estado, 1 si Docker no esta disponible o la consulta fallo. De `up`, `down`,
`fpga start` y `fpga stop`: 0 si terminaron bien, 1 si fallo un paso, 130 si
se interrumpieron con Ctrl+C.
"""

from __future__ import annotations

import argparse
import sys
import textwrap
from collections.abc import Sequence

from .commands import SubprocessRunner
from .fpga import ReactorState, ReactorStatus, SimulatedReactor, get_reactor_status
from .profiles import DEFAULT_PROFILE, PROFILES, Profile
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


def format_reactor(profile: Profile, reactor: ReactorStatus, *, detail: bool = False) -> str:
    """Texto que imprime `fpga status`."""
    lines = [f"Reactor simulado ({profile.name.lower()}): {reactor.state.label}"]
    for label, value in (("Ensayo", reactor.name), ("Operador", reactor.operator)):
        if value:
            lines.append(f"  {label}: {value}")
    if reactor.message:
        lines.append(_wrap(reactor.message, "  ", "  "))
    if detail and reactor.detail:
        lines.append(_indent(reactor.detail, "    "))
    elif reactor.state is ReactorState.UNKNOWN and reactor.detail:
        lines.append("  Para ver el error: python3 -m sse_launcher fpga status --detail")
    return "\n".join(lines)


def _reactor(args: argparse.Namespace) -> SimulatedReactor | None:
    profile = PROFILES[args.profile]
    if not profile.simulated_fpga:
        print(f"El perfil «{profile.key}» no tiene reactor simulado.", file=sys.stderr)
        return None
    return SimulatedReactor(profile, SubprocessRunner())


def cmd_fpga_status(args: argparse.Namespace) -> int:
    reactor = _reactor(args)
    if reactor is None:
        return 1
    status = get_reactor_status(reactor.profile, reactor.runner)
    print(format_reactor(reactor.profile, status, detail=args.detail))
    return 1 if status.state is ReactorState.UNKNOWN else 0


FPGA_INTERRUPTED = (
    "Interrumpido: la señal puede haberse publicado igual. "
    "`python3 -m sse_launcher fpga status` muestra cómo quedó."
)


def cmd_fpga_start(args: argparse.Namespace) -> int:
    reactor = _reactor(args)
    if reactor is None:
        return 1
    try:
        outcome = reactor.start(print_event, name=args.name, operator=args.operator)
    except KeyboardInterrupt:
        print("\n" + _wrap(FPGA_INTERRUPTED, "", ""))
        return 130
    return _finish(outcome, f"Reactor simulado encendido. Tiempo real: {reactor.realtime_url}")


def cmd_fpga_stop(args: argparse.Namespace) -> int:
    reactor = _reactor(args)
    if reactor is None:
        return 1
    try:
        outcome = reactor.stop(print_event)
    except KeyboardInterrupt:
        print("\n" + _wrap(FPGA_INTERRUPTED, "", ""))
        return 130
    return _finish(outcome, "Reactor simulado apagado. La operación quedó en Históricos.")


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

    fpga = commands.add_parser(
        "fpga",
        help="reactor simulado (solo desarrollo): lo enciende, lo apaga o muestra su estado",
    )
    fpga_commands = fpga.add_subparsers(dest="fpga_command", required=True, metavar="acción")
    fpga_start = fpga_commands.add_parser(
        "start", help="enciende el reactor simulado: el SSE abre una operación"
    )
    _add_profile(fpga_start, "usar")
    fpga_start.add_argument(
        "--name", default="", help="nombre del ensayo (opcional)"
    )
    fpga_start.add_argument(
        "--operator", default="", help="operador responsable (opcional)"
    )
    fpga_start.set_defaults(func=cmd_fpga_start)
    fpga_stop = fpga_commands.add_parser(
        "stop", help="apaga el reactor simulado: el SSE cierra la operación"
    )
    _add_profile(fpga_stop, "usar")
    fpga_stop.set_defaults(func=cmd_fpga_stop)
    fpga_status = fpga_commands.add_parser(
        "status", help="muestra si el reactor simulado está encendido"
    )
    _add_profile(fpga_status, "consultar")
    fpga_status.add_argument(
        "--detail", action="store_true", help="muestra la señal publicada o el error"
    )
    fpga_status.set_defaults(func=cmd_fpga_status)

    args = parser.parse_args(argv)
    # Una terminal sin UTF-8 no puede mostrar las tildes ni la cruz: se
    # reemplazan en lugar de cortar la salida con un error.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
