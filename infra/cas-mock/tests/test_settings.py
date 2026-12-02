from cas_mock.settings import Settings


def test_defaults() -> None:
    settings = Settings.from_env({})

    assert settings.ticket_ttl_seconds == 10
    assert settings.slo_enabled is False
    assert settings.slo_target_base is None


def test_lee_las_variables_de_entorno() -> None:
    settings = Settings.from_env(
        {
            "TICKET_TTL_SECONDS": "120",
            "SLO_ENABLED": "True",
            "SLO_TARGET_BASE": "http://backend:8000/",
        }
    )

    assert settings.ticket_ttl_seconds == 120
    assert settings.slo_enabled is True
    assert settings.slo_target_base == "http://backend:8000"


def test_slo_target_base_vacio_es_none() -> None:
    assert Settings.from_env({"SLO_TARGET_BASE": " "}).slo_target_base is None
