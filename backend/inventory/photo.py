"""Leitura de uma foto para o inventário: a imagem decodificada, a data do EXIF e a miniatura."""

import io
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import BinaryIO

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
    # O EXIF traz a marca ou o modelo da câmera.
    has_camera_data: bool


def exif_has_camera_data(image: Image.Image) -> bool:
    """O EXIF da imagem aberta traz a marca (`Make`) ou o modelo (`Model`) da câmera."""
    exif = image.getexif()
    return any(
        isinstance(value := exif.get(tag), str) and value.strip()
        for tag in (ExifTags.Base.Make, ExifTags.Base.Model)
    )


def read_camera_data(path: Path) -> bool | None:
    """Só o EXIF do arquivo, sem decodificar os pixels; vazio quando ele não abre."""
    try:
        with Image.open(path) as image:
            return exif_has_camera_data(image)
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None


def read_exif_date(source: Path | BinaryIO) -> datetime | None:
    """Só o `DateTimeOriginal` do arquivo; vazio quando ele não tem a data ou não abre."""
    try:
        with Image.open(source) as image:
            exif = image.getexif().get_ifd(ExifTags.IFD.Exif)
            return date_from_exif(exif.get(ExifTags.Base.DateTimeOriginal))
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None


def decode_photo(path: Path) -> DecodedPhoto:
    """Abre a foto uma vez, por inteiro: lê o `DateTimeOriginal` e devolve a imagem já na
    orientação do EXIF."""
    try:
        with Image.open(path) as original:
            exif = original.getexif().get_ifd(ExifTags.IFD.Exif)
            exif_date = date_from_exif(exif.get(ExifTags.Base.DateTimeOriginal))
            has_camera_data = exif_has_camera_data(original)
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
    return DecodedPhoto(image, exif_date, has_camera_data)


def encode_webp(image: Image.Image, side: int, quality: int) -> bytes:
    """A imagem em WebP com o lado maior de até `side` px; a imagem recebida não muda."""
    has_alpha = image.mode in _ALPHA_MODES or "transparency" in image.info
    reduced = image.convert("RGBA" if has_alpha else "RGB")
    reduced.thumbnail((side, side), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    reduced.save(buffer, format="WEBP", quality=quality)
    return buffer.getvalue()


def make_thumbnail(image: Image.Image) -> bytes:
    """A miniatura WebP de até 320 px."""
    return encode_webp(image, THUMBNAIL_SIDE, THUMBNAIL_QUALITY)
