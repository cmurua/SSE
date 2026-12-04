# Tope de descargas de CSV simultaneas por usuario.
import pytest

from app.domains.exports.limits import ConcurrentExportLimiter, ExportLimitExceeded


def test_tope_por_usuario():
    limiter = ConcurrentExportLimiter(max_per_user=2)
    limiter.acquire("ana")
    release = limiter.acquire("ana")

    with pytest.raises(ExportLimitExceeded):
        limiter.acquire("ana")
    # Cada usuario tiene su cupo.
    limiter.acquire("juan")

    release()
    limiter.acquire("ana")
    assert limiter.in_progress("ana") == 2


def test_liberar_dos_veces_no_devuelve_dos_cupos():
    limiter = ConcurrentExportLimiter(max_per_user=1)
    release = limiter.acquire("ana")
    release()
    release()
    assert limiter.in_progress("ana") == 0

    limiter.acquire("ana")
    with pytest.raises(ExportLimitExceeded):
        limiter.acquire("ana")


def test_slot_libera_si_falla_antes_de_entregar_el_cupo():
    limiter = ConcurrentExportLimiter(max_per_user=1)
    with pytest.raises(LookupError), limiter.slot("ana"):
        raise LookupError("operacion inexistente")
    assert limiter.in_progress("ana") == 0

    # Sin error, el cupo queda tomado hasta que se lo libere.
    with limiter.slot("ana") as release:
        pass
    assert limiter.in_progress("ana") == 1
    release()
    assert limiter.in_progress("ana") == 0


def test_el_tope_tiene_que_ser_positivo():
    with pytest.raises(ValueError):
        ConcurrentExportLimiter(max_per_user=0)
