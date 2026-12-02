# Configuracion por variables de entorno. Son pocas y sin validaciones
# cruzadas, asi que alcanza con os.environ y no hace falta pydantic-settings.
import os
from collections.abc import Mapping
from dataclasses import dataclass

_TRUE_VALUES = {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    # Vida de un service ticket sin validar. 10 s es el default de Apereo CAS;
    # se puede alargar para validar a mano con curl un ticket copiado del
    # navegador.
    ticket_ttl_seconds: float = 10
    # Si /logout avisa el cierre a cada service con un POST de Single Logout.
    slo_enabled: bool = False
    # Origen al que se manda el POST de Single Logout en lugar del origen del
    # service. Existe por Docker: el service es una URL del navegador
    # (http://localhost:5173/...) y, dentro del contenedor del mock,
    # `localhost` es el propio mock. En compose vale http://backend:8000.
    # Vacio: se usa el service tal cual (el mock corriendo fuera de Docker).
    slo_target_base: str | None = None
    # Lo maximo que /logout espera a cada POST de Single Logout.
    slo_timeout_seconds: float = 3

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> "Settings":
        defaults = cls()
        return cls(
            ticket_ttl_seconds=float(env.get("TICKET_TTL_SECONDS", defaults.ticket_ttl_seconds)),
            slo_enabled=env.get("SLO_ENABLED", "").strip().lower() in _TRUE_VALUES,
            slo_target_base=env.get("SLO_TARGET_BASE", "").strip().rstrip("/") or None,
            slo_timeout_seconds=float(env.get("SLO_TIMEOUT_SECONDS", defaults.slo_timeout_seconds)),
        )
