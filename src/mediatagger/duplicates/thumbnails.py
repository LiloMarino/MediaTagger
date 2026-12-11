"""A miniatura do original de uma duplicata, gerada sob demanda e guardada no estado."""

import hashlib
import os
import threading
from pathlib import Path

from ..inventory.photo import decode_photo, make_thumbnail
from ..inventory.service import thumbnails_dir

ORIGINALS_DIR_NAME = "originals"


def _originals_dir() -> Path:
    path = thumbnails_dir() / ORIGINALS_DIR_NAME
    path.mkdir(exist_ok=True)
    return path


def original_thumbnail(path: str) -> Path:
    """A miniatura WebP da foto, lida sem alterá-la. O nome do arquivo guardado leva o caminho,
    o tamanho e o mtime: uma foto que mudou ganha miniatura nova."""
    info = os.stat(path)
    key = hashlib.sha256(f"{path}|{info.st_size}|{info.st_mtime_ns}".encode()).hexdigest()[:32]
    target = _originals_dir() / f"{key}.webp"
    if not target.is_file():
        content = make_thumbnail(decode_photo(Path(path)).image)
        temporary = target.with_suffix(f".{threading.get_ident()}.tmp")
        temporary.write_bytes(content)
        os.replace(temporary, target)
    return target
