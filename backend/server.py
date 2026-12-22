"""Fábrica do app FastAPI: API sob `/api`, build do frontend e a guarda do Host e do Origin."""

import os
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from .api import router
from .apply.routes import router as apply_router
from .classification.routes import router as classification_router
from .classification.service import local_now
from .cleanup.routes import router as cleanup_router
from .digikam.routes import router as library_router
from .duplicates.routes import router as duplicates_router
from .evaluation.routes import router as evaluation_router
from .flow import router as flow_router
from .folders.routes import router as tags_router
from .hd.routes import router as hd_router
from .history import router as history_router
from .inventory.routes import router as inventory_router
from .jobs import JobRunner
from .journal import mark_interrupted as mark_journal_interrupted
from .review.routes import router as review_router
from .setup import router as setup_router
from .similarity.embedder import EmbedderLoader, OnnxEmbedderLoader
from .state import StateDatabase
from .trash.routes import router as trash_router
from .xmp import ExifTool

STATIC_DIR = Path(__file__).parent / "static"
LOCAL_HOSTS = ("127.0.0.1", "localhost")
VITE_PORT = 5173
MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

MISSING_BUILD_PAGE = """<!doctype html>
<html lang="pt-BR">
<head><meta charset="utf-8"><title>MediaTagger</title></head>
<body style="font-family: sans-serif; max-width: 40rem; margin: 3rem auto">
<h1>MediaTagger</h1>
<p>O frontend ainda não foi gerado. Na raiz do projeto, rode
<code>pnpm run setup</code> e <code>pnpm build:frontend</code>, e recarregue esta página.</p>
</body>
</html>"""


def _allowed_origins(port: int, dev: bool) -> set[str]:
    origins = {f"http://{host}:{port}" for host in LOCAL_HOSTS}
    if dev:
        origins |= {f"http://{host}:{VITE_PORT}" for host in LOCAL_HOSTS}
    return origins


def create_app(
    port: int,
    *,
    dev: bool | None = None,
    transport: httpx.BaseTransport | None = None,
    clock: Callable[[], datetime] = local_now,
    static_dir: Path = STATIC_DIR,
    embedder_loader: EmbedderLoader | None = None,
) -> FastAPI:
    """O app que atende em `127.0.0.1:<port>`. `transport` troca o transporte HTTP do cliente
    do modelo, `clock` o relógio local do horário de parada, `embedder_loader` o carregador do
    modelo de embedding das fotos parecidas; `dev` vem de MEDIATAGGER_DEV=1
    quando não é dado."""
    if dev is None:
        dev = os.environ.get("MEDIATAGGER_DEV") == "1"
    allowed_hosts = {f"{host}:{port}" for host in LOCAL_HOSTS}
    allowed_origins = _allowed_origins(port, dev)

    database = StateDatabase()
    jobs = JobRunner(database)

    # O banco do estado abre com o servidor, no app e no modo dev: as migrations rodam e o
    # trabalho e a execução do diário que estavam `running` quando o app morreu viram
    # `interrupted`.
    @asynccontextmanager
    async def lifespan(running: FastAPI) -> AsyncIterator[None]:
        database.open()
        jobs.mark_interrupted()
        mark_journal_interrupted(database)
        try:
            yield
        finally:
            jobs.shutdown()
            running.state.exiftool.close()
            database.close()

    app = FastAPI(
        title="MediaTagger",
        docs_url=None,
        redoc_url=None,
        separate_input_output_schemas=False,
        lifespan=lifespan,
    )
    app.state.transport = transport
    app.state.embedder_loader = embedder_loader or OnnxEmbedderLoader(transport=transport)
    app.state.clock = clock
    app.state.database = database
    app.state.jobs = jobs
    app.state.exiftool = ExifTool()

    # Todo pedido passa por esta guarda antes de qualquer rota: o Host barra o DNS rebinding e
    # o Origin, nos pedidos que mudam algo, barra o site que age em nome de quem usa o app.
    @app.middleware("http")
    async def guard_host_and_origin(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.headers.get("host") not in allowed_hosts:
            return JSONResponse({"detail": "Host não permitido."}, status_code=403)
        if request.method in MUTATING_METHODS and request.headers.get("origin") not in (
            allowed_origins
        ):
            return JSONResponse({"detail": "Origin não permitido."}, status_code=403)
        return await call_next(request)

    app.include_router(router)
    app.include_router(evaluation_router)
    app.include_router(inventory_router)
    app.include_router(hd_router)
    app.include_router(classification_router)
    app.include_router(library_router)
    app.include_router(tags_router)
    app.include_router(review_router)
    app.include_router(duplicates_router)
    app.include_router(cleanup_router)
    app.include_router(apply_router)
    app.include_router(history_router)
    app.include_router(trash_router)
    app.include_router(flow_router)
    app.include_router(setup_router)

    @app.get("/{path:path}", include_in_schema=False)
    def serve_frontend(path: str) -> Response:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404)
        index = static_dir / "index.html"
        if not index.is_file():
            return HTMLResponse(MISSING_BUILD_PAGE)
        candidate = (static_dir / path).resolve()
        if candidate.is_file() and candidate.is_relative_to(static_dir.resolve()):
            return FileResponse(candidate)
        return FileResponse(index)

    return app
