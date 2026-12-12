"""A data de uma mídia: o EXIF da foto ou o `creation_time` do vídeo, depois o nome do arquivo,
depois o mtime."""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

# `exif` e `container` são a data que o próprio arquivo grava: o EXIF da foto e o `creation_time` do
# contêiner do vídeo.
DateSource = Literal["exif", "container", "filename", "mtime"]

EXIF_FORMAT = "%Y:%m:%d %H:%M:%S"
NANOSECONDS = 1_000_000_000

# `IMG_20240131_153000.jpg`, `VID_20240131_153000.mp4`, `20240131_153000.jpg`,
# `PXL_20240131_153000123.jpg`, `Screenshot_20240131-153000.png`: data, separador e hora.
_DATE_AND_TIME = re.compile(r"(?<!\d)((?:19|20)\d{2})(\d{2})(\d{2})[_-](\d{2})(\d{2})(\d{2})")
# `IMG-20240131-WA0001.jpg`: o WhatsApp só dá a data.
_DATE_ONLY = re.compile(r"(?<!\d)((?:19|20)\d{2})(\d{2})(\d{2})-WA\d+", re.IGNORECASE)


EMBEDDED_SOURCES: tuple[DateSource, ...] = ("exif", "container")


@dataclass(frozen=True)
class TakenDate:
    value: datetime
    source: DateSource


def date_from_exif(text: object) -> datetime | None:
    """O `DateTimeOriginal` ("2024:01:31 15:30:00"); data zerada ou ilegível não conta."""
    if not isinstance(text, str):
        return None
    try:
        return datetime.strptime(text.strip()[:19], EXIF_FORMAT)
    except ValueError:
        return None


def _filename_date(name: str) -> tuple[datetime, bool] | None:
    """A data do nome e se ele traz também a hora."""
    for pattern in (_DATE_AND_TIME, _DATE_ONLY):
        match = pattern.search(name)
        if match is None:
            continue
        try:
            year, month, day, *time = (int(group) for group in match.groups())
            hour, minute, second = time or (0, 0, 0)
            return datetime(year, month, day, hour, minute, second), bool(time)
        except ValueError:
            continue
    return None


def date_from_filename(name: str) -> datetime | None:
    found = _filename_date(name)
    return None if found is None else found[0]


def has_reliable_time(name: str, date_source: str | None) -> bool:
    """O horário do dia de `taken_at` é o da câmera: vem do EXIF, do contêiner do vídeo ou de um
    nome com data e hora. O mtime e a data só do WhatsApp (que cai em 00:00) não dizem a hora em que
    a mídia foi feita."""
    if date_source in EMBEDDED_SOURCES:
        return True
    if date_source == "filename":
        found = _filename_date(name)
        return found is not None and found[1]
    return False


def date_from_mtime(mtime_ns: int) -> datetime:
    return datetime.fromtimestamp(mtime_ns / NANOSECONDS)


def resolve_date(
    name: str,
    mtime_ns: int,
    exif_date: datetime | None,
    container_date: datetime | None = None,
) -> TakenDate:
    """A primeira fonte que responde, na ordem EXIF ou contêiner (a foto tem a primeira, o vídeo
    a segunda), nome, mtime."""
    if exif_date is not None:
        return TakenDate(exif_date, "exif")
    if container_date is not None:
        return TakenDate(container_date, "container")
    from_name = date_from_filename(name)
    if from_name is not None:
        return TakenDate(from_name, "filename")
    return TakenDate(date_from_mtime(mtime_ns), "mtime")
