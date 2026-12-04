# Configuracion centralizada via variables de entorno (pydantic-settings).
# Un unico modelo de Settings; los distintos entornos (dev/staging/prod)
# se resuelven con archivos .env distintos, no con clases separadas.
from functools import lru_cache
from urllib.parse import urlsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.mqtt.topics import DEFAULT_SERMO_TOPIC, SERMO_QOS

# El navegador no escribe estos puertos en el header Origin.
_DEFAULT_PORTS = {"http": 80, "https": 443}

SESSION_IDLE_MIN_MINUTES = 2


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: str = "development"
    log_level: str = "INFO"

    database_url: str

    # --- Autenticacion con CAS (ver docs/decisions/0003-autenticacion-con-cas.md)
    # Dos URLs de CAS porque el navegador y el backend no lo alcanzan por el
    # mismo nombre: en Docker el backend no llega al `localhost` del host, y
    # el navegador no resuelve el nombre del servicio (`cas-mock`).
    # `cas_url` es la que ve el navegador (redirecciones a /login y /logout).
    cas_url: str = "https://autenticar.unc.edu.ar"
    # La que usa el backend para validar tickets. Sin valor, se usa `cas_url`.
    cas_internal_url: str | None = None
    # Origen publico del SSE, sin barra final. Obligatoria: de ella salen la
    # service URL que se registra en CAS y el origen que se acepta en el
    # WebSocket, y un valor por defecto equivocado se notaria recien cuando
    # CAS rechace el ticket.
    cas_service_url: str
    cas_timeout_seconds: float = 5
    # Atiende el POST de Single Logout que manda CAS al cerrar la sesion
    # desde otro sistema de la UNC.
    cas_slo_enabled: bool = True

    # --- Sesion de servidor
    session_cookie_name: str = "sse_session"
    # False solo en desarrollo por HTTP: con Secure el navegador no manda la
    # cookie si el sitio no es HTTPS.
    session_cookie_secure: bool = True
    # Inactividad maxima (ADR 0007). Solo la extiende POST /auth/activity.
    # Minimo 2: el frontend avisa 60 s antes del cierre, y tiene que quedar
    # al menos un minuto sin aviso. Un valor menor falla al arrancar.
    session_idle_minutes: int = Field(default=5, ge=SESSION_IDLE_MIN_MINUTES)
    session_max_hours: int = 12

    realtime_max_latency_seconds: int = 2

    # --- Limites de uso (ver app/domains/exports/limits.py y
    # app/websocket/dependencies.py)
    # Descargas de CSV en curso a la vez por usuario. La que pasa el tope
    # recibe 429.
    exports_max_concurrent_per_user: int = Field(default=2, ge=1)
    # WebSockets abiertos a la vez por sesion. Una pestana usa dos
    # (reactor.state y realtime.samples). El que pasa el tope se cierra con
    # 1013 y el cliente reintenta con backoff.
    ws_max_connections_per_session: int = Field(default=20, ge=2)

    # --- Senal SERMO por MQTT (ver docs/decisions/0004-representacion-sermo.md)
    # El estado de operacion del reactor NO se deriva de la base: llega como
    # mensaje MQTT publicado por la FPGA. Apagar `mqtt_enabled` deja el backend
    # levantado sin ingesta, util para correr solo la API contra datos ya
    # cargados (seed) sin necesitar un broker.
    mqtt_enabled: bool = True
    mqtt_host: str = "mqtt"
    mqtt_port: int = 1883
    mqtt_username: str | None = None
    mqtt_password: str | None = None
    mqtt_topic_sermo: str = DEFAULT_SERMO_TOPIC
    mqtt_qos: int = SERMO_QOS
    # Identificador de cliente ante el broker. Debe ser UNICO: dos clientes
    # con el mismo identifier se desconectan mutuamente en un bucle.
    mqtt_client_id: str = "sse-backend"
    mqtt_keepalive_seconds: int = 60
    mqtt_reconnect_min_seconds: float = 1.0
    mqtt_reconnect_max_seconds: float = 30.0
    # Antirrebote del SERMO OFF: el cierre de la operacion se confirma recien
    # despues de este plazo, y un ON que llega antes retoma la misma
    # operacion. Sin esto, una senal que rebota parte el ensayo en muchas
    # operaciones de una o ninguna muestra. El cierre queda con la hora del
    # OFF; lo unico que se demora es el aviso. 0 lo desactiva.
    sermo_end_debounce_seconds: float = Field(default=2.0, ge=0)

    # --- Toma de datos
    # "simulated" genera las muestras (desarrollo); "main_pc" las lee de la PC
    # principal del reactor (sin implementar, ver
    # app/domains/reactor_data/sources/main_pc.py).
    acquisition_source: str = "simulated"
    acquisition_interval_seconds: float = 1.0
    # La FPGA senaliza que el reactor opera, pero no sabe quien lo conduce.
    # Hasta que se defina de donde sale ese dato, las operaciones se abren con
    # este operador (ver ADR 0004).
    acquisition_default_operator: str = "Desconocido"
    acquisition_default_notes: str | None = "Operacion registrada automaticamente al recibir SERMO."
    # Muestras que se guardan en memoria mientras la base no responde, para
    # volcarlas cuando vuelve. 3600 = una hora a 1 Hz; pasado eso se descartan
    # las mas viejas (ver docs/decisions/0006-mecanismo-lectura-tiempo-real.md).
    acquisition_max_pending_samples: int = 3600

    # --- Reintento ante una caida de la base
    # Lo usan las transiciones de SERMO (abrir/cerrar la operacion) y la
    # escritura de muestras. El backoff arranca en el minimo y se duplica
    # hasta el maximo; el pool de SQLAlchemy se reconecta solo en cada intento.
    # El maximo es bajo a proposito: es lo que puede tardar el tiempo real en
    # volver despues de que la base se recupera.
    db_retry_min_seconds: float = 1.0
    db_retry_max_seconds: float = 10.0

    @property
    def cas_validate_url(self) -> str:
        """Service URL: la misma en el /login de CAS y en la validacion.

        CAS compara las dos textualmente, asi que se arma en un solo lugar.
        """
        return f"{self.cas_service_url}/api/v1/auth/validate"

    @property
    def allowed_origin(self) -> str:
        """Origen (`scheme://host[:port]`) de `cas_service_url`.

        Es el valor que un navegador manda en el header `Origin`, y el
        WebSocket lo compara textualmente. Por eso se escribe como lo escribe
        el navegador (RFC 6454): esquema y host en minusculas y sin el puerto
        por defecto. Si no, `https://SSE.unc.edu.ar` o `https://...:443` en
        la configuracion rechazarian todos los WebSocket. Descarta el path
        por si `cas_service_url` llegara a tener uno.
        """
        parts = urlsplit(self.cas_service_url)
        scheme = parts.scheme.lower()
        # `hostname` ya viene en minusculas y sin usuario ni puerto.
        host = parts.hostname or ""
        if ":" in host:
            host = f"[{host}]"  # IPv6
        port = parts.port
        if port is None or _DEFAULT_PORTS.get(scheme) == port:
            return f"{scheme}://{host}"
        return f"{scheme}://{host}:{port}"

    @field_validator("cas_internal_url", mode="before")
    @classmethod
    def _empty_cas_internal_url_is_none(cls, value: object) -> object:
        # `CAS_INTERNAL_URL=` en el .env llega como "" y no como ausente; las
        # dos formas tienen que significar "usar CAS_URL".
        if isinstance(value, str) and not value.strip():
            return None
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
