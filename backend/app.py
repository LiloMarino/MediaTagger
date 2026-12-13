"""Ponto de entrada: o servidor local numa thread e a janela do app."""

import contextlib
import ctypes
import socket
import sys
import threading
import time
import webbrowser
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol, cast

import httpx
import uvicorn
from fastapi import FastAPI

from .config import state_dir
from .jobs import JobRunner
from .server import create_app
from .state import UnknownStateDatabaseError, check_state_database

WINDOW_TITLE = "MediaTagger"
MB_ICONERROR = 0x10
APP_USER_MODEL_ID = "MediaTagger.App"
WINDOW_SIZE = (1280, 820)
# O mesmo desenho do favicon do `frontend/`, nos tamanhos de 16 a 256 px que o Windows usa.
ICON_PATH = Path(__file__).parent / "assets" / "icon.ico"
LOG_FILE_NAME = "mediatagger.log"
READY_TIMEOUT_SECONDS = 15.0
STOP_TIMEOUT_SECONDS = 5.0
CLOSE_DIALOG_TITLE = "Fechar o MediaTagger?"
CLOSE_DIALOG_MESSAGE = (
    "Há tarefa em andamento ou na fila. Ao fechar, a que está rodando para depois do arquivo em "
    "curso e pode ser retomada depois, e a fila é descartada. Fechar mesmo?"
)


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


def guard_closing(window: Any, jobs: JobRunner) -> None:
    """Fechar a janela com tarefa rodando ou na fila pede confirmação. Confirmado, a fila é
    descartada, a parada do trabalho em curso é pedida e a janela fecha; recusado, o handler
    devolve `False` e a janela continua aberta."""

    def on_closing() -> bool:
        if not jobs.has_work():
            return True
        if not window.create_confirmation_dialog(CLOSE_DIALOG_TITLE, CLOSE_DIALOG_MESSAGE):
            return False
        jobs.discard_queue()
        jobs.request_stop()
        return True

    window.events.closing += on_closing


def claim_taskbar_identity() -> None:
    """A barra de tarefas do Windows agrupa as janelas pelo AppUserModelID do processo e mostra
    o ícone do dono desse ID. Pelo `python.exe`, o ID herdado é o do Python; com um ID próprio,
    definido antes de a janela existir, a barra usa o ícone da janela."""
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)


def open_window(url: str, toolkit: WindowToolkit | None, jobs: JobRunner | None = None) -> bool:
    """Abre a janela com o WebView2 e só volta quando ela fecha. `False` quando não deu para
    abrir a janela."""
    if toolkit is None:
        return False
    try:
        claim_taskbar_identity()
        window = toolkit.create_window(
            WINDOW_TITLE, url, width=WINDOW_SIZE[0], height=WINDOW_SIZE[1]
        )
        if jobs is not None:
            guard_closing(window, jobs)
        toolkit.start(gui="edgechromium", icon=str(ICON_PATH))
    except Exception:
        return False
    return True


def show_error_dialog(message: str) -> None:
    """Mostra o erro numa caixa nativa do Windows, com o ícone de erro e o título do app."""
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, message, WINDOW_TITLE, MB_ICONERROR)


def wait_forever() -> None:
    with contextlib.suppress(KeyboardInterrupt):
        threading.Event().wait()


def run(
    *,
    toolkit: WindowToolkit | None = None,
    open_browser: Callable[[str], object] = webbrowser.open,
    wait: Callable[[], None] = wait_forever,
    show_error: Callable[[str], object] = show_error_dialog,
) -> None:
    """Sobe o servidor, abre a janela e, quando ela fecha, encerra o servidor. Sem WebView2, o
    navegador padrão abre a mesma URL e o servidor segue vivo até o processo ser interrompido.
    Um banco do estado de outra versão é recusado antes de o servidor subir: o motivo aparece
    em `show_error` e o app encerra."""
    state_dir()
    try:
        check_state_database()
    except UnknownStateDatabaseError as error:
        show_error(str(error))
        return
    sock = bind_free_port()
    app = create_app(sock.getsockname()[1])
    server = LocalServer(app, sock)
    server.start()
    try:
        wait_until_ready(server.url)
        window_toolkit = toolkit if toolkit is not None else load_window_toolkit()
        if not open_window(server.url, window_toolkit, app.state.jobs):
            open_browser(server.url)
            wait()
    finally:
        server.stop()


def ensure_output_streams() -> None:
    """Sem console (executável com janela, `pythonw`), `sys.stdout` e `sys.stderr` são `None`: o
    log do uvicorn e qualquer traceback precisam de um destino. Cada stream ausente vira o
    `mediatagger.log` da pasta de estado, em append e gravado a cada linha."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    log = open(  # noqa: SIM115  (o arquivo vive até o fim do processo)
        state_dir() / LOG_FILE_NAME, "a", encoding="utf-8", buffering=1
    )
    if sys.stdout is None:
        sys.stdout = log
    if sys.stderr is None:
        sys.stderr = log


def main() -> None:
    ensure_output_streams()
    run()
