"""Leitura de uma foto para o inventário: a data do EXIF e a miniatura WebP."""

import io
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PIL import ExifTags, Image, ImageOps, UnidentifiedImageError

from ..media import MediaError
from .dates import date_from_exif

THUMBNAIL_SIDE = 320
THUMBNAIL_QUALITY = 80
_ALPHA_MODES = {"RGBA", "LA", "PA"}


@dataclass(frozen=True)
class PhotoReading:
    exif_date: datetime | None
    thumbnail_webp: bytes


def read_photo(path: Path) -> PhotoReading:
    """Abre a foto uma vez: lê o `DateTimeOriginal` e gera a miniatura já na orientação do EXIF."""
    try:
        with Image.open(path) as original:
            exif = original.getexif().get_ifd(ExifTags.IFD.Exif)
            exif_date = date_from_exif(exif.get(ExifTags.Base.DateTimeOriginal))
            # O JPEG decodifica já reduzido, o que poupa a maior parte do tempo nas fotos grandes.
            original.draft("RGB", (THUMBNAIL_SIDE, THUMBNAIL_SIDE))
            image = ImageOps.exif_transpose(original)
            has_alpha = image.mode in _ALPHA_MODES or "transparency" in image.info
            image = image.convert("RGBA" if has_alpha else "RGB")
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
    ) as error:
        raise MediaError("Não foi possível abrir o arquivo como imagem.") from error
    image.thumbnail((THUMBNAIL_SIDE, THUMBNAIL_SIDE), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="WEBP", quality=THUMBNAIL_QUALITY)
    return PhotoReading(exif_date, buffer.getvalue())
