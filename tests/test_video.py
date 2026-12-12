import io
from datetime import UTC, datetime
from pathlib import Path

import pytest
from PIL import Image

from backend import tools
from backend.inventory import video
from backend.inventory.ffmpeg import FFMPEG_MISSING_REASON
from backend.media import MediaError
from helpers import make_video


def test_the_info_has_the_duration_and_the_creation_time_in_local_time(tmp_path: Path) -> None:
    path = make_video(tmp_path / "a.mp4", seconds=2, creation_time="2024-01-31T15:30:00Z")

    info = video.read_video_info(path)

    assert info.duration_seconds == pytest.approx(2, abs=0.1)
    assert info.created_at == datetime(2024, 1, 31, 15, 30, tzinfo=UTC).astimezone().replace(
        tzinfo=None
    )


def test_without_creation_time_the_info_has_no_date(tmp_path: Path) -> None:
    path = make_video(tmp_path / "a.mp4")

    info = video.read_video_info(path)

    assert info.created_at is None
    assert info.duration_seconds == pytest.approx(1, abs=0.1)


@pytest.mark.parametrize("zero", ["1970-01-01T00:00:00Z", "1904-01-01T00:00:00Z"])
def test_a_zeroed_creation_time_is_not_a_date(tmp_path: Path, zero: str) -> None:
    path = make_video(tmp_path / "a.mp4", creation_time=zero)

    assert video.read_video_info(path).created_at is None


def test_a_frame_is_a_jpeg_with_the_video_size(tmp_path: Path) -> None:
    path = make_video(tmp_path / "a.mp4", size="320x180")

    frame = video.extract_frame(path, 0.5)

    assert Image.open(io.BytesIO(frame)).size == (320, 180)


def test_a_frame_past_the_end_is_a_media_error(tmp_path: Path) -> None:
    path = make_video(tmp_path / "a.mp4")

    with pytest.raises(MediaError):
        video.extract_frame(path, 50)


def test_the_spread_frames_sit_in_the_middle_of_equal_slices_of_the_duration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = make_video(tmp_path / "a.mp4", seconds=12)
    instants: list[float] = []
    original = video.extract_frame

    def spy(source: Path, seconds: float) -> bytes:
        instants.append(seconds)
        return original(source, seconds)

    monkeypatch.setattr(video, "extract_frame", spy)

    frames = video.spread_frames(path, 12, 6)

    assert instants == pytest.approx([1, 3, 5, 7, 9, 11])
    assert all(frame is not None for frame in frames)
    assert len(set(frames)) == 6


def test_without_ffmpeg_the_video_reports_where_to_install_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tools.shutil, "which", lambda name: None)

    with pytest.raises(MediaError) as error:
        video.read_video_info(tmp_path / "a.mp4")

    assert str(error.value) == FFMPEG_MISSING_REASON
