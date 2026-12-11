from collections.abc import Callable, Iterator
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from helpers import BASE_URL, PORT
from mediatagger.server import create_app

Handler = Callable[[httpx.Request], httpx.Response]
ClientFactory = Callable[..., TestClient]


@pytest.fixture(autouse=True)
def app_dirs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """APPDATA e LOCALAPPDATA apontam para a pasta temporária em todo teste."""
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "localappdata"))
    monkeypatch.delenv("MEDIATAGGER_DEV", raising=False)
    (tmp_path / "localappdata").mkdir()
    return tmp_path


@pytest.fixture
def make_client() -> Iterator[ClientFactory]:
    # O cliente entra como contexto: o lifespan abre o banco do estado e, ao sair, para o trabalho.
    with ExitStack() as stack:

        def factory(
            handler: Handler | None = None,
            *,
            dev: bool | None = None,
            static_dir: Path | None = None,
            clock: Callable[[], datetime] | None = None,
        ) -> TestClient:
            transport = httpx.MockTransport(handler) if handler else None
            extra: dict[str, Any] = {}
            if static_dir:
                extra["static_dir"] = static_dir
            if clock:
                extra["clock"] = clock
            app = create_app(PORT, dev=dev, transport=transport, **extra)
            return stack.enter_context(TestClient(app, base_url=BASE_URL))

        yield factory


@pytest.fixture
def client(make_client: ClientFactory) -> TestClient:
    return make_client()
