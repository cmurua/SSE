# Configuracion de CAS: las dos propiedades derivadas y el fallback de
# CAS_INTERNAL_URL. Se construye Settings sin .env y con las variables de CAS
# borradas del entorno: dentro de Docker el contenedor ya las trae cargadas
# (env_file del compose) y el test no tiene que depender de esos valores.
import pytest

from app.config.settings import Settings

CAS_ENV_VARS = ("CAS_URL", "CAS_INTERNAL_URL", "CAS_SERVICE_URL")


@pytest.fixture(autouse=True)
def _sin_variables_de_cas(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in CAS_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "database_url": "postgresql+psycopg://u:p@db:5432/sse",
        "cas_service_url": "http://localhost:5173",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_la_service_url_es_el_endpoint_de_validacion_del_backend():
    settings = make_settings(cas_service_url="https://sse.unc.edu.ar")

    assert settings.cas_validate_url == "https://sse.unc.edu.ar/api/v1/auth/validate"


@pytest.mark.parametrize(
    ("service_url", "origin"),
    [
        ("http://localhost:5173", "http://localhost:5173"),
        ("https://sse.unc.edu.ar", "https://sse.unc.edu.ar"),
        # Un path no forma parte del origen que manda el navegador.
        ("https://unc.edu.ar/sse", "https://unc.edu.ar"),
        ("http://localhost:5173/", "http://localhost:5173"),
        # Se escribe como lo escribe el navegador en el header Origin, que el
        # WebSocket compara textualmente: minusculas y sin puerto por defecto.
        ("https://SSE.Unc.edu.ar", "https://sse.unc.edu.ar"),
        ("HTTPS://sse.unc.edu.ar", "https://sse.unc.edu.ar"),
        ("https://sse.unc.edu.ar:443", "https://sse.unc.edu.ar"),
        ("http://localhost:80", "http://localhost"),
        ("https://sse.unc.edu.ar:8443", "https://sse.unc.edu.ar:8443"),
        ("http://[::1]:5173", "http://[::1]:5173"),
    ],
)
def test_el_origen_permitido_es_el_de_la_service_url(service_url: str, origin: str):
    assert make_settings(cas_service_url=service_url).allowed_origin == origin


def test_cas_service_url_es_obligatoria():
    with pytest.raises(ValueError, match="cas_service_url"):
        Settings(_env_file=None, database_url="postgresql+psycopg://u:p@db/sse")


def test_por_defecto_apunta_al_autenticador_de_la_unc():
    settings = make_settings()

    assert settings.cas_url == "https://autenticar.unc.edu.ar"
    assert settings.cas_internal_url is None


def test_cas_internal_url_vacia_equivale_a_no_definirla(monkeypatch: pytest.MonkeyPatch):
    # Es lo que queda en el .env al seguir el ejemplo de .env.example para
    # apuntar al CAS real: `CAS_INTERNAL_URL=`.
    monkeypatch.setenv("CAS_INTERNAL_URL", "")

    assert make_settings().cas_internal_url is None
