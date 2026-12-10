"""A data de uma mídia: EXIF, depois o nome do arquivo, depois o mtime."""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

DateSource = Literal["exif", "filename", "mtime"]

EXIF_FORMAT = "%Y:%m:%d %H:%M:%S"
NANOSECONDS = 1_000_000_000

# `IMG_20240131_153000.jpg`, `VID_20240131_153000.mp4`, `20240131_153000.jpg`,
# `PXL_20240131_153000123.jpg`, `Screenshot_20240131-153000.png`: data, separador e hora.
_DATE_AND_TIME = re.compile(r"(?<!\d)((?:19|20)\d{2})(\d{2})(\d{2})[_-](\d{2})(\d{2})(\d{2})")
# `IMG-20240131-WA0001.jpg`: o WhatsApp só dá a data.
_DATE_ONLY = re.compile(r"(?<!\d)((?:19|20)\d{2})(\d{2})(\d{2})-WA\d+", re.IGNORECASE)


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


def date_from_filename(name: str) -> datetime | None:
    for pattern in (_DATE_AND_TIME, _DATE_ONLY):
        match = pattern.search(name)
        if match is None:
            continue
        try:
            year, month, day, *time = (int(group) for group in match.groups())
            hour, minute, second = time or (0, 0, 0)
            return datetime(year, month, day, hour, minute, second)
        except ValueError:
            continue
    return None


def date_from_mtime(mtime_ns: int) -> datetime:
    return datetime.fromtimestamp(mtime_ns / NANOSECONDS)


def resolve_date(name: str, mtime_ns: int, exif_date: datetime | None) -> TakenDate:
    """A primeira fonte que responde, na ordem EXIF, nome, mtime."""
    if exif_date is not None:
        return TakenDate(exif_date, "exif")
    from_name = date_from_filename(name)
    if from_name is not None:
        return TakenDate(from_name, "filename")
    return TakenDate(date_from_mtime(mtime_ns), "mtime")
