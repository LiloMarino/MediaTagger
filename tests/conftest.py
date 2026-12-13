import shutil
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from backend import state
from backend.server import create_app
from backend.similarity.embedder import EmbedderLoader
from backend.xmp import ExifTool
from helpers import BASE_URL, PORT, FakeEmbedderLoader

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


@pytest.fixture(scope="session")
def migrated_state_file(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """O banco do estado com todas as migrations aplicadas, feito uma vez por processo de teste."""
    path = tmp_path_factory.mktemp("state-template") / state.STATE_DB_NAME
    engine = state.create_state_engine(path)
    state.upgrade_to_head(engine)
    engine.dispose()
    return path


@pytest.fixture(autouse=True)
def state_from_migrated_file(monkeypatch: pytest.MonkeyPatch, migrated_state_file: Path) -> None:
    """O banco que nasce em `StateDatabase.open()` parte da cópia do arquivo já migrado; o
    `upgrade_to_head` de verdade continua rodando em cima dele e confere que está na cabeça."""
    upgrade = state.upgrade_to_head

    def upgrade_from_copy(engine: Engine) -> None:
        target = Path(str(engine.url.database))
        if not target.exists():
            shutil.copyfile(migrated_state_file, target)
        upgrade(engine)

    monkeypatch.setattr(state, "upgrade_to_head", upgrade_from_copy)


class SharedExifTool(ExifTool):
    """O exiftool que vários testes de um mesmo processo dividem: `close()` do app e dos testes
    não o fecha, só `release()`."""

    def close(self) -> None:
        pass

    def release(self) -> None:
        super().close()


@pytest.fixture(scope="session")
def exiftool() -> Iterator[ExifTool]:
    """Um processo do exiftool por processo de teste, aberto no primeiro uso."""
    tool = SharedExifTool()
    yield tool
    tool.release()


@pytest.fixture
def make_client(exiftool: ExifTool) -> Iterator[ClientFactory]:
    # O cliente entra como contexto: o lifespan abre o banco do estado e, ao sair, para o trabalho.
    with ExitStack() as stack:

        def factory(
            handler: Handler | None = None,
            *,
            dev: bool | None = None,
            static_dir: Path | None = None,
            clock: Callable[[], datetime] | None = None,
            embedder_loader: EmbedderLoader | None = None,
        ) -> TestClient:
            transport = httpx.MockTransport(handler) if handler else None
            extra: dict[str, Any] = {}
            if static_dir:
                extra["static_dir"] = static_dir
            if clock:
                extra["clock"] = clock
            # Sem o carregador do teste, o modelo de embedding está indisponível: nada é baixado.
            loader = embedder_loader or FakeEmbedderLoader(error="modelo indisponível no teste")
            app = create_app(PORT, dev=dev, transport=transport, embedder_loader=loader, **extra)
            app.state.exiftool = exiftool
            return stack.enter_context(TestClient(app, base_url=BASE_URL))

        yield factory


@pytest.fixture
def client(make_client: ClientFactory) -> TestClient:
    return make_client()
