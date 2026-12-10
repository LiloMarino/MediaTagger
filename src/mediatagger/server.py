"""Fábrica do app FastAPI: API sob `/api`, build do frontend e a guarda do Host e do Origin."""

import os
from collections.abc import Awaitable, Callable
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from .api import router

STATIC_DIR = Path(__file__).parent / "static"
LOCAL_HOSTS = ("127.0.0.1", "localhost")
VITE_PORT = 5173
MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

MISSING_BUILD_PAGE = """<!doctype html>
<html lang="pt-BR">
<head><meta charset="utf-8"><title>MediaTagger</title></head>
<body style="font-family: sans-serif; max-width: 40rem; margin: 3rem auto">
<h1>MediaTagger</h1>
<p>O frontend ainda não foi gerado. Na pasta <code>web/</code>, rode
<code>npm install</code> e <code>npm run build</code>, e recarregue esta página.</p>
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
    static_dir: Path = STATIC_DIR,
) -> FastAPI:
    """O app que atende em `127.0.0.1:<port>`. `transport` troca o transporte HTTP do cliente
    do modelo; `dev` vem de MEDIATAGGER_DEV=1 quando não é dado."""
    if dev is None:
        dev = os.environ.get("MEDIATAGGER_DEV") == "1"
    allowed_hosts = {f"{host}:{port}" for host in LOCAL_HOSTS}
    allowed_origins = _allowed_origins(port, dev)

    app = FastAPI(
        title="MediaTagger",
        docs_url=None,
        redoc_url=None,
        separate_input_output_schemas=False,
    )
    app.state.transport = transport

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
