from pathlib import Path

import pytest

from mediatagger import tools
from mediatagger.tools import find_tool, searched_places


def freeze(monkeypatch: pytest.MonkeyPatch, folder: Path) -> None:
    monkeypatch.setattr("sys.frozen", True, raising=False)
    monkeypatch.setattr("sys.executable", str(folder / "MediaTagger.exe"))


def test_frozen_app_prefers_the_tool_next_to_the_executable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "tools").mkdir()
    bundled = tmp_path / "tools" / "exiftool.exe"
    bundled.write_bytes(b"")
    freeze(monkeypatch, tmp_path)
    monkeypatch.setattr(tools.shutil, "which", lambda name: f"C:/Outro/{name}.exe")

    assert find_tool("exiftool") == str(bundled)


def test_frozen_app_falls_back_to_the_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    freeze(monkeypatch, tmp_path)
    monkeypatch.setattr(tools.shutil, "which", lambda name: f"C:/Outro/{name}.exe")

    assert find_tool("ffmpeg") == "C:/Outro/ffmpeg.exe"


def test_frozen_app_without_the_tool_anywhere_finds_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    freeze(monkeypatch, tmp_path)
    monkeypatch.setattr(tools.shutil, "which", lambda name: None)

    assert find_tool("ffmpeg") is None


def test_running_from_code_ignores_a_tools_folder_next_to_the_interpreter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "ffmpeg.exe").write_bytes(b"")
    monkeypatch.delattr("sys.frozen", raising=False)
    monkeypatch.setattr("sys.executable", str(tmp_path / "python.exe"))
    monkeypatch.setattr(tools.shutil, "which", lambda name: f"C:/Outro/{name}.exe")

    assert find_tool("ffmpeg") == "C:/Outro/ffmpeg.exe"


def test_the_searched_places_follow_where_the_app_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delattr("sys.frozen", raising=False)
    assert searched_places() == "no PATH"

    freeze(monkeypatch, tmp_path)
    assert "ao lado do executável" in searched_places()
    assert "PATH" in searched_places()
