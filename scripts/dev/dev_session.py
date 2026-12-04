#!/usr/bin/env python3
"""Abre una sesion de DESARROLLO sin pasar por CAS e imprime su cookie.

Sirve para probar la API desde la terminal: curl y los scripts no pueden
completar el login de CAS, que es una navegacion con formulario. Crea la
misma fila en `user_sessions` que crearia un login, asi que el backend la
acepta igual, en REST y en los WebSocket.

    docker compose exec backend python /scripts/dev/dev_session.py
    docker compose exec backend python /scripts/dev/dev_session.py --user ana --hours 2

Se imprime solo el valor de la cookie, para usarlo asi:

    curl -b "sse_session=<valor>" http://localhost:8000/api/v1/auth/me

La sesion vence a las `--hours` horas, y antes si pasa SESSION_IDLE_MINUTES
(5 por defecto) sin avisar actividad. Solo cuenta POST /auth/activity, como
en el SPA: las demas requests y los WebSocket abiertos no la extienden (ver
docs/decisions/0007-inactividad-de-sesion.md). Para mantenerla viva:

    curl -X POST -H "X-Client-Ajax: 1" -b "sse_session=<valor>" \
        http://localhost:8000/api/v1/auth/activity

Se cierra como cualquier otra, con GET /api/v1/auth/logout y esa cookie.

`create_dev_session()` la usa tambien scripts/perf/realtime_latency.py.
"""
from __future__ import annotations

import argparse
import secrets
import sys
from datetime import UTC, datetime, timedelta

# IP que queda registrada en la sesion: no hubo un request de un navegador.
DEV_SESSION_IP = "127.0.0.1"


def create_dev_session(user: str, hours: float) -> str:
    """Crea la sesion y devuelve el valor de la cookie."""
    # Imports locales: `--help` no tiene por que necesitar la configuracion
    # completa de la app ni la base.
    from app.db.session import SessionLocal
    from app.domains.auth.repository import SessionRepository
    from app.domains.auth.service import hash_secret

    raw = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    with SessionLocal() as db:
        SessionRepository(db).create(
            session_hash=hash_secret(raw),
            user_id=user,
            cas_user=user,
            names=None,
            last_names=None,
            # No hubo ticket de CAS, pero la columna es unica y obligatoria.
            # Uno aleatorio que CAS nunca va a mandar en un Single Logout.
            service_ticket_hash=hash_secret(f"dev-session-{secrets.token_hex(16)}"),
            ip_address=DEV_SESSION_IP,
            now=now,
            expires_at=now + timedelta(hours=hours),
        )
    return raw


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--user", default="dev", help="`_id` de CAS de la sesion (default: dev)")
    parser.add_argument(
        "--hours", type=float, default=8, help="vida maxima de la sesion en horas (default: 8)"
    )
    args = parser.parse_args()
    if args.hours <= 0:
        parser.error("--hours tiene que ser mayor que 0")

    print(create_dev_session(args.user, args.hours))
    return 0


if __name__ == "__main__":
    sys.exit(main())
