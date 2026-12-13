import ctypes
import socket
import sys
import threading
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from PIL import Image

from backend import app as app_module
from backend.config import state_dir
from backend.jobs import JobContext, JobRunner
from backend.state import StateDatabase, state_database_path
from helpers import make_database_with_revision, start_job


class FakeEvent:
    """O evento do pywebview: `+=` registra o handler."""

    def __init__(self) -> None:
        self.handlers: list[Callable[[], bool | None]] = []

    def __iadd__(self, handler: Callable[[], bool | None]) -> "FakeEvent":
        self.handlers.append(handler)
        return self

    def fire(self) -> bool:
        """Dispara o evento; um handler que devolve `False` cancela, como no pywebview."""
        return all(handler() is not False for handler in self.handlers)


class FakeEvents:
    def __init__(self) -> None:
        self.closing = FakeEvent()


class FakeWindow:
    """A janela dos testes: guarda o evento `closing` e responde ao diálogo de confirmação."""

    def __init__(self, confirm_answer: bool = True) -> None:
        self.events = FakeEvents()
        self.confirm_answer = confirm_answer
        self.dialogs: list[tuple[str, str]] = []

    def create_confirmation_dialog(self, title: str, message: str) -> bool:
        self.dialogs.append((title, message))
        return self.confirm_answer


class FakeToolkit:
    """O pywebview dos testes: guarda a chamada e nunca abre janela."""

    def __init__(self, fail_on_start: bool = False) -> None:
        self.fail_on_start = fail_on_start
        self.windows: list[tuple[str, str, dict[str, Any]]] = []
        self.window = FakeWindow()
        self.started_with: dict[str, Any] | None = None
        self.server_answered_during_window: bool | None = None

    def create_window(self, title: str, url: str, **options: Any) -> FakeWindow:
        self.windows.append((title, url, options))
        return self.window

    def start(self, **options: Any) -> None:
        self.started_with = options
        if self.fail_on_start:
            raise RuntimeError("WebView2 ausente")
        url = self.windows[0][1]
        self.server_answered_during_window = httpx.get(f"{url}/api/health").is_success


def server_is_down(url: str) -> bool:
    """O servidor parou quando a porta volta a aceitar um bind: ninguém mais a escuta. O bind
    responde na hora; o connect a uma porta fechada leva 2 s no Windows."""
    host, port = url.removeprefix("http://").split(":")
    with socket.socket() as probe:
        try:
            probe.bind((host, int(port)))
        except OSError:
            return False
        return True


def test_bind_free_port_listens_only_on_loopback() -> None:
    sock = app_module.bind_free_port()
    try:
        host, port = sock.getsockname()
        assert host == "127.0.0.1"
        assert port > 0
    finally:
        sock.close()


def test_window_opens_on_the_local_server_and_closing_it_stops_the_server() -> None:
    toolkit = FakeToolkit()
    opened_in_browser: list[str] = []

    app_module.run(toolkit=toolkit, open_browser=opened_in_browser.append, wait=lambda: None)

    title, url, _ = toolkit.windows[0]
    assert title == "MediaTagger"
    assert url.startswith("http://127.0.0.1:")
    assert toolkit.started_with == {"gui": "edgechromium", "icon": str(app_module.ICON_PATH)}
    assert toolkit.server_answered_during_window is True
    assert opened_in_browser == []
    assert server_is_down(url)


def test_without_webview2_the_browser_opens_and_the_server_stays_alive_until_interrupted() -> None:
    toolkit = FakeToolkit(fail_on_start=True)
    opened_in_browser: list[str] = []
    alive_while_waiting: list[bool] = []

    def wait() -> None:
        alive_while_waiting.append(httpx.get(f"{opened_in_browser[0]}/api/health").is_success)

    app_module.run(toolkit=toolkit, open_browser=opened_in_browser.append, wait=wait)

    assert opened_in_browser[0] == toolkit.windows[0][1]
    assert alive_while_waiting == [True]
    assert server_is_down(opened_in_browser[0])


def test_without_pywebview_the_browser_opens(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(app_module, "load_window_toolkit", lambda: None)
    opened_in_browser: list[str] = []

    app_module.run(open_browser=opened_in_browser.append, wait=lambda: None)

    assert len(opened_in_browser) == 1


def test_state_folder_and_database_are_created_on_start(app_dirs) -> None:
    app_module.run(toolkit=FakeToolkit(), open_browser=lambda url: None, wait=lambda: None)
    state = app_dirs / "localappdata" / "mediatagger"
    assert state.is_dir()
    assert (state / "state.sqlite").is_file()


def test_a_refused_state_database_shows_the_message_and_does_not_start_the_server(
    app_dirs, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_database_with_revision(state_database_path(), "0012")
    toolkit = FakeToolkit()
    shown: list[str] = []
    created: list[int] = []
    monkeypatch.setattr(app_module, "create_app", lambda port: created.append(port))

    app_module.run(
        toolkit=toolkit, open_browser=lambda url: None, wait=lambda: None, show_error=shown.append
    )

    assert len(shown) == 1
    assert "versão de teste" in shown[0]
    assert str(state_database_path().parent) in shown[0]
    assert created == []
    assert toolkit.windows == []


def test_a_known_state_database_shows_no_error(app_dirs) -> None:
    shown: list[str] = []

    app_module.run(
        toolkit=FakeToolkit(),
        open_browser=lambda url: None,
        wait=lambda: None,
        show_error=shown.append,
    )

    assert shown == []


def test_the_error_dialog_uses_the_native_message_box(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[Any, ...]] = []

    class FakeUser32:
        def MessageBoxW(self, *args: Any) -> int:
            calls.append(args)
            return 1

    class FakeWindll:
        user32 = FakeUser32()

    monkeypatch.setattr(app_module.sys, "platform", "win32")
    monkeypatch.setattr(ctypes, "windll", FakeWindll(), raising=False)

    app_module.show_error_dialog("Mensagem")

    assert calls == [(None, "Mensagem", "MediaTagger", 0x10)]


def test_wait_until_ready_gives_up(monkeypatch: pytest.MonkeyPatch) -> None:
    sock = app_module.bind_free_port()
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    try:
        with pytest.raises(RuntimeError):
            app_module.wait_until_ready(url, timeout=0.3)
    finally:
        sock.close()


# --- fechar a janela com um trabalho rodando ------------------------------------------------


class RunningJob:
    """Um trabalho que só termina quando o teste libera."""

    def __init__(self) -> None:
        self.database = StateDatabase()
        self.database.open()
        self.jobs = JobRunner(self.database)
        self.release = threading.Event()
        self.started = threading.Event()
        self.stop_seen = False

    def start(self) -> None:
        def work(context: JobContext) -> None:
            self.started.set()
            self.release.wait(5)
            self.stop_seen = context.stop_requested

        start_job(self.jobs, "evaluation", 1, done=0, total=10, work=work)
        assert self.started.wait(5)

    def finish(self) -> None:
        self.release.set()
        self.jobs.wait(5)
        self.database.close()


@pytest.fixture
def running_job():
    job = RunningJob()
    yield job
    job.finish()


def test_closing_without_a_running_job_asks_nothing(app_dirs) -> None:
    database = StateDatabase()
    database.open()
    window = FakeWindow()
    app_module.guard_closing(window, JobRunner(database))

    assert window.events.closing.fire() is True
    assert window.dialogs == []
    database.close()


def test_closing_with_a_running_job_asks_and_confirming_requests_the_stop(running_job) -> None:
    running_job.start()
    window = FakeWindow(confirm_answer=True)
    app_module.guard_closing(window, running_job.jobs)

    assert window.events.closing.fire() is True

    assert len(window.dialogs) == 1
    running_job.finish()
    assert running_job.stop_seen is True


def test_closing_with_only_a_queued_task_asks_and_confirming_discards_the_queue(
    running_job,
) -> None:
    running_job.start()
    ran: list[str] = []
    start_job(
        running_job.jobs, "inventory", None, done=0, total=1, work=lambda context: ran.append("x")
    )
    window = FakeWindow(confirm_answer=True)
    app_module.guard_closing(window, running_job.jobs)

    assert window.events.closing.fire() is True

    assert running_job.jobs.overview().queued == []
    running_job.finish()
    # O trabalho em curso parou; o da fila nunca começou.
    assert running_job.stop_seen is True
    assert ran == []


def test_declining_keeps_the_window_open_and_the_job_running(running_job) -> None:
    running_job.start()
    window = FakeWindow(confirm_answer=False)
    app_module.guard_closing(window, running_job.jobs)

    assert window.events.closing.fire() is False

    assert running_job.jobs.is_running()
    running_job.finish()
    assert running_job.stop_seen is False


def test_the_window_opened_by_the_app_is_guarded(app_dirs) -> None:
    toolkit = FakeToolkit()
    app_module.run(toolkit=toolkit, open_browser=lambda url: None, wait=lambda: None)

    assert len(toolkit.window.events.closing.handlers) == 1


@pytest.mark.skipif(sys.platform != "win32", reason="AppUserModelID é do Windows")
def test_the_window_takes_its_own_taskbar_identity_before_opening() -> None:
    app_module.run(toolkit=FakeToolkit(), open_browser=lambda url: None, wait=lambda: None)

    model_id = ctypes.c_wchar_p()
    ctypes.windll.shell32.GetCurrentProcessExplicitAppUserModelID(ctypes.byref(model_id))
    assert model_id.value == app_module.APP_USER_MODEL_ID


def test_window_icon_has_the_sizes_windows_uses() -> None:
    with Image.open(app_module.ICON_PATH) as icon:
        sizes = icon.info["sizes"]
    assert {(16, 16), (32, 32), (48, 48), (256, 256)} <= set(sizes)


def test_without_a_console_the_streams_become_the_log_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("sys.stdout", None)
    monkeypatch.setattr("sys.stderr", None)

    app_module.ensure_output_streams()
    stream = sys.stdout
    try:
        assert stream is not None and sys.stderr is stream
        print("primeira linha")
        print("segunda linha", file=sys.stderr)
        log = state_dir() / app_module.LOG_FILE_NAME
        assert log.read_text(encoding="utf-8") == "primeira linha\nsegunda linha\n"
    finally:
        if stream is not None:
            stream.close()


def test_the_log_file_keeps_what_an_earlier_run_wrote(monkeypatch: pytest.MonkeyPatch) -> None:
    log = state_dir() / app_module.LOG_FILE_NAME
    log.write_text("antes\n", encoding="utf-8")
    monkeypatch.setattr("sys.stdout", None)
    monkeypatch.setattr("sys.stderr", None)

    app_module.ensure_output_streams()
    stream = sys.stdout
    try:
        print("depois")
    finally:
        if stream is not None:
            stream.close()

    assert log.read_text(encoding="utf-8") == "antes\ndepois\n"


def test_the_streams_that_exist_are_left_alone() -> None:
    stdout, stderr = sys.stdout, sys.stderr

    app_module.ensure_output_streams()

    assert (sys.stdout, sys.stderr) == (stdout, stderr)
    assert not (state_dir() / app_module.LOG_FILE_NAME).exists()
