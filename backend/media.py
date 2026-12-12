"""Imagem pronta para o modelo: orientação do EXIF aplicada, lado maior reduzido, JPEG."""

import base64
import io
from pathlib import Path
from typing import BinaryIO

from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

JPEG_QUALITY = 85

# O HEIC abre pelo mesmo Image.open dos outros formatos.
register_heif_opener()


class MediaError(Exception):
    """A mídia não abre como imagem; a mensagem é para quem usa o app."""


def prepare_image(source: Path | BinaryIO, max_side: int) -> bytes:
    """O JPEG que o modelo recebe. A origem é só lida; a imagem menor que `max_side` não cresce."""
    try:
        with Image.open(source) as original:
            image = ImageOps.exif_transpose(original).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise MediaError("Não foi possível abrir o arquivo como imagem.") from error
    image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=JPEG_QUALITY)
    return buffer.getvalue()


def jpeg_data_url(image_jpeg: bytes) -> str:
    return "data:image/jpeg;base64," + base64.b64encode(image_jpeg).decode("ascii")
