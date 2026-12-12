"""Leitura de um vídeo só com o ffmpeg: a data de gravação, a duração e os quadros."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from ..media import MediaError
from .ffmpeg import last_error_line, run_ffmpeg

# O lado maior de um quadro extraído: o mesmo da foto da lupa da Limpeza.
FRAME_SIDE = 1600
# Contêineres sem data gravam o instante zero: 1970 (Unix) e 1904 (QuickTime) não são data de
# gravação.
_FIRST_VALID_YEAR = 1971

# O ffmpeg descreve o arquivo no stderr: o `creation_time` do contêiner com 4 espaços de
# recuo, o de cada stream com 6, e a linha `Duration:` do contêiner.
_CONTAINER_CREATION_TIME = re.compile(r"^ {4}creation_time\s*:\s*(\S.*?)\s*$", re.MULTILINE)
_STREAM_CREATION_TIME = re.compile(r"^ {6}creation_time\s*:\s*(\S.*?)\s*$", re.MULTILINE)
_DURATION = re.compile(r"^\s*Duration:\s*(\d+):(\d{2}):(\d{2}(?:\.\d+)?)", re.MULTILINE)


@dataclass(frozen=True)
class VideoInfo:
    # O instante de gravação do contêiner no horário local, sem fuso: o mesmo referencial do
    # `taken_at` de uma foto. Vazio quando o arquivo não traz a data ou traz a data zerada.
    created_at: datetime | None
    duration_seconds: float | None


def _parse_creation_time(text: str) -> datetime | None:
    """O `creation_time` do ffmpeg ("2024-01-31T15:30:00.000000Z", em UTC) no horário local."""
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.year < _FIRST_VALID_YEAR:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone().replace(tzinfo=None)


def read_video_info(path: Path) -> VideoInfo:
    """A data de gravação e a duração do vídeo. O ffmpeg sem arquivo de saída descreve a entrada e
    sai com erro: o que importa é o texto."""
    result = run_ffmpeg(["-hide_banner", "-i", str(path)])
    text = result.stderr.decode("utf-8", errors="replace")
    created_at = None
    for pattern in (_CONTAINER_CREATION_TIME, _STREAM_CREATION_TIME):
        found = pattern.search(text)
        if found is not None:
            created_at = _parse_creation_time(found.group(1))
            if created_at is not None:
                break
    duration = None
    found = _DURATION.search(text)
    if found is not None:
        hours, minutes, seconds = found.groups()
        duration = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    return VideoInfo(created_at, duration)


def extract_frame(path: Path, seconds: float) -> bytes:
    """O quadro do vídeo no instante `seconds`, em JPEG com o lado maior de até `FRAME_SIDE`. O
    arquivo é só lido."""
    result = run_ffmpeg(
        [
            "-v",
            "error",
            "-ss",
            f"{max(seconds, 0):.3f}",
            "-i",
            str(path),
            "-frames:v",
            "1",
            "-vf",
            f"scale='min({FRAME_SIDE},iw)':-2",
            "-pix_fmt",
            "yuvj420p",
            "-f",
            "image2pipe",
            "-c:v",
            "mjpeg",
            "-q:v",
            "2",
            "-",
        ]
    )
    if not result.stdout:
        reason = last_error_line(result) if result.returncode != 0 else "nenhum quadro nesse ponto"
        raise MediaError(f"O FFmpeg não conseguiu ler um quadro do vídeo: {reason}")
    return result.stdout


def middle_frame(path: Path, duration_seconds: float | None) -> bytes:
    """O quadro do meio da duração; sem duração conhecida, o primeiro."""
    return extract_frame(path, (duration_seconds or 0) / 2)


def spread_frames(path: Path, duration_seconds: float, count: int) -> list[bytes | None]:
    """`count` quadros espalhados pela duração, cada um no centro de uma fatia igual dela (com 6:
    1/12, 3/12, ..., 11/12). O quadro ilegível vira `None`."""
    frames: list[bytes | None] = []
    for index in range(count):
        try:
            frames.append(extract_frame(path, duration_seconds * (2 * index + 1) / (2 * count)))
        except MediaError:
            frames.append(None)
    return frames
