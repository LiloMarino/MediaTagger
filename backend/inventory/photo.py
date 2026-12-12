"""Leitura de uma foto para o inventário: a imagem decodificada, a data do EXIF e a miniatura."""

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
class DecodedPhoto:
    # Os pixels em tamanho cheio e na orientação do EXIF: a impressão digital e a miniatura saem
    # desta mesma decodificação.
    image: Image.Image
    exif_date: datetime | None


def decode_photo(path: Path) -> DecodedPhoto:
    """Abre a foto uma vez, por inteiro: lê o `DateTimeOriginal` e devolve a imagem já na
    orientação do EXIF."""
    try:
        with Image.open(path) as original:
            exif = original.getexif().get_ifd(ExifTags.IFD.Exif)
            exif_date = date_from_exif(exif.get(ExifTags.Base.DateTimeOriginal))
            image = ImageOps.exif_transpose(original)
            image.load()
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
    ) as error:
        raise MediaError("Não foi possível abrir o arquivo como imagem.") from error
    return DecodedPhoto(image, exif_date)


def make_thumbnail(image: Image.Image) -> bytes:
    """A miniatura WebP de até 320 px; a imagem recebida não muda."""
    has_alpha = image.mode in _ALPHA_MODES or "transparency" in image.info
    thumbnail = image.convert("RGBA" if has_alpha else "RGB")
    thumbnail.thumbnail((THUMBNAIL_SIDE, THUMBNAIL_SIDE), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    thumbnail.save(buffer, format="WEBP", quality=THUMBNAIL_QUALITY)
    return buffer.getvalue()
