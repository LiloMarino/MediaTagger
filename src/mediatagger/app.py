"""Ponto de entrada: o servidor local numa thread e a janela do app."""

import contextlib
import socket
import threading
import time
import webbrowser
from collections.abc import Callable
from typing import Any, Protocol, cast

import httpx
import uvicorn
from fastapi import FastAPI

from .config import state_dir
from .server import create_app

WINDOW_TITLE = "MediaTagger"
WINDOW_SIZE = (1280, 820)
READY_TIMEOUT_SECONDS = 15.0
STOP_TIMEOUT_SECONDS = 5.0


class WindowToolkit(Protocol):
    """A parte do pywebview que o app usa; os testes entregam um dublê."""

    def create_window(self, title: str, url: str, **options: Any) -> Any: ...

    def start(self, **options: Any) -> None: ...


class LocalServer:
    """O uvicorn numa thread, preso a um socket que já nasceu em 127.0.0.1."""

    def __init__(self, app: FastAPI, sock: socket.socket) -> None:
        self._sock = sock
        self._server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        self._thread = threading.Thread(
            target=self._server.run, kwargs={"sockets": [sock]}, daemon=True
        )

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._sock.getsockname()[1]}"

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=STOP_TIMEOUT_SECONDS)
        self._sock.close()


def bind_free_port() -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    return sock


def wait_until_ready(url: str, timeout: float = READY_TIMEOUT_SECONDS) -> None:
    deadline = time.monotonic() + timeout
    while True:
        try:
            if httpx.get(f"{url}/api/health", timeout=1.0).is_success:
                return
        except httpx.HTTPError:
            pass
        if time.monotonic() >= deadline:
            raise RuntimeError("O servidor local não respondeu a tempo.")
        time.sleep(0.05)


def load_window_toolkit() -> WindowToolkit | None:
    """O pywebview, ou `None` quando ele não carrega (por exemplo, sem o .NET)."""
    try:
        import webview

        return cast(WindowToolkit, webview)
    except Exception:
        return None


def open_window(url: str, toolkit: WindowToolkit | None) -> bool:
    """Abre a janela com o WebView2 e só volta quando ela fecha. `False` quando não deu para
    abrir a janela."""
    if toolkit is None:
        return False
    try:
        toolkit.create_window(WINDOW_TITLE, url, width=WINDOW_SIZE[0], height=WINDOW_SIZE[1])
        toolkit.start(gui="edgechromium")
    except Exception:
        return False
    return True


def wait_forever() -> None:
    with contextlib.suppress(KeyboardInterrupt):
        threading.Event().wait()


def run(
    *,
    toolkit: WindowToolkit | None = None,
    open_browser: Callable[[str], object] = webbrowser.open,
    wait: Callable[[], None] = wait_forever,
) -> None:
    """Sobe o servidor, abre a janela e, quando ela fecha, encerra o servidor. Sem WebView2, o
    navegador padrão abre a mesma URL e o servidor segue vivo até o processo ser interrompido."""
    state_dir()
    sock = bind_free_port()
    server = LocalServer(create_app(sock.getsockname()[1]), sock)
    server.start()
    try:
        wait_until_ready(server.url)
        if not open_window(server.url, toolkit if toolkit is not None else load_window_toolkit()):
            open_browser(server.url)
            wait()
    finally:
        server.stop()


def main() -> None:
    run()
