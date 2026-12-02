# Fixtures del mock: un reloj manual para vencer tickets sin esperar y un
# transporte httpx que registra los POST de Single Logout sin red.
from collections.abc import Callable
from urllib.parse import parse_qs

import httpx
import pytest
from fastapi.testclient import TestClient

from cas_mock.main import create_app
from cas_mock.settings import Settings


class ManualClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class SloRecorder:
    """Transporte que guarda cada POST de Single Logout y responde `status`."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.status = 200
        self.error: Exception | None = None

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return httpx.Response(self.status)

    def logout_requests(self) -> list[str]:
        return [parse_qs(r.content.decode())["logoutRequest"][0] for r in self.requests]


@pytest.fixture
def clock() -> ManualClock:
    return ManualClock()


@pytest.fixture
def slo() -> SloRecorder:
    return SloRecorder()


@pytest.fixture
def make_client(clock: ManualClock, slo: SloRecorder) -> Callable[..., TestClient]:
    def factory(**settings: object) -> TestClient:
        values: dict[str, object] = {"ticket_ttl_seconds": 10, "slo_enabled": True}
        values.update(settings)
        app = create_app(
            Settings(**values),  # type: ignore[arg-type]
            clock=clock,
            slo_transport=httpx.MockTransport(slo.handler),
        )
        return TestClient(app, follow_redirects=False)

    return factory


@pytest.fixture
def client(make_client: Callable[..., TestClient]) -> TestClient:
    return make_client()
