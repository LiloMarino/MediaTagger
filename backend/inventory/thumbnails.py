"""As miniaturas WebP guardadas no diretório de estado: a de cada item da entrada (pelo id) e a de
cada foto da Biblioteca (pelo caminho, tamanho e mtime)."""

import hashlib
import os
import threading
from pathlib import Path

from PIL import Image

from ..config import state_dir
from .photo import decode_photo, make_thumbnail

THUMBNAILS_DIR_NAME = "thumbnails"
ORIGINALS_DIR_NAME = "originals"


def thumbnails_dir() -> Path:
    path = state_dir() / THUMBNAILS_DIR_NAME
    path.mkdir(exist_ok=True)
    return path


def thumbnail_path(item_id: int) -> Path:
    return thumbnails_dir() / f"{item_id}.webp"


def write_thumbnail(target: Path, content: bytes) -> None:
    """Grava por arquivo temporário e troca: quem lê vê a miniatura inteira ou nenhuma."""
    temporary = target.with_suffix(f".{threading.get_ident()}.tmp")
    temporary.write_bytes(content)
    os.replace(temporary, target)


def original_thumbnail_path(path: str, size: int, mtime_ns: int) -> Path:
    """Onde mora a miniatura da foto da Biblioteca. O nome do arquivo leva o caminho, o tamanho e
    o mtime: uma foto que mudou ganha miniatura nova."""
    key = hashlib.sha256(f"{path}|{size}|{mtime_ns}".encode()).hexdigest()[:32]
    folder = thumbnails_dir() / ORIGINALS_DIR_NAME
    folder.mkdir(exist_ok=True)
    return folder / f"{key}.webp"


def store_original_thumbnail(path: str, size: int, mtime_ns: int, image: Image.Image) -> Path:
    """Grava a miniatura a partir da imagem já decodificada da foto da Biblioteca."""
    target = original_thumbnail_path(path, size, mtime_ns)
    write_thumbnail(target, make_thumbnail(image))
    return target


def original_thumbnail(path: str) -> Path:
    """A miniatura da foto da Biblioteca: a que a fase de hashes guardou, ou, se falta, a gerada
    agora com a foto lida sem alterá-la."""
    info = os.stat(path)
    target = original_thumbnail_path(path, info.st_size, info.st_mtime_ns)
    if not target.is_file():
        store_original_thumbnail(
            path, info.st_size, info.st_mtime_ns, decode_photo(Path(path)).image
        )
    return target
