import socket
from typing import Any

import httpx
import pytest

from mediatagger import app as app_module


class FakeToolkit:
    """O pywebview dos testes: guarda a chamada e nunca abre janela."""

    def __init__(self, fail_on_start: bool = False) -> None:
        self.fail_on_start = fail_on_start
        self.windows: list[tuple[str, str, dict[str, Any]]] = []
        self.started_with: dict[str, Any] | None = None
        self.server_answered_during_window: bool | None = None

    def create_window(self, title: str, url: str, **options: Any) -> None:
        self.windows.append((title, url, options))

    def start(self, **options: Any) -> None:
        self.started_with = options
        if self.fail_on_start:
            raise RuntimeError("WebView2 ausente")
        url = self.windows[0][1]
        self.server_answered_during_window = httpx.get(f"{url}/api/health").is_success


def server_is_down(url: str) -> bool:
    host, port = url.removeprefix("http://").split(":")
    with socket.socket() as probe:
        return probe.connect_ex((host, int(port))) != 0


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
    assert toolkit.started_with == {"gui": "edgechromium"}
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


def test_state_folder_is_created_on_start(app_dirs) -> None:
    app_module.run(toolkit=FakeToolkit(), open_browser=lambda url: None, wait=lambda: None)
    assert (app_dirs / "localappdata" / "mediatagger").is_dir()


def test_wait_until_ready_gives_up(monkeypatch: pytest.MonkeyPatch) -> None:
    sock = app_module.bind_free_port()
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    try:
        with pytest.raises(RuntimeError):
            app_module.wait_until_ready(url, timeout=0.3)
    finally:
        sock.close()
