"""As miniaturas WebP guardadas no diretório de estado: a de cada item da entrada (pelo id) e a de
cada foto da Biblioteca (pelo caminho, tamanho e mtime)."""

import hashlib
import io
import os
import threading
from pathlib import Path

from PIL import Image

from ..config import state_dir
from .photo import decode_photo, encode_webp, make_thumbnail
from .video import middle_frame

THUMBNAILS_DIR_NAME = "thumbnails"
ORIGINALS_DIR_NAME = "originals"
PREVIEWS_DIR_NAME = "previews"
# O lado maior da foto da lupa da Limpeza: maior que a miniatura, bem menor que o original.
PREVIEW_SIDE = 1600
PREVIEW_QUALITY = 85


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


def preview_path(item_id: int, size: int, mtime_ns: int) -> Path:
    """Onde mora a foto de 1600 px da lupa. O nome leva o tamanho e o mtime do original: uma foto
    que mudou ganha uma prévia nova."""
    folder = thumbnails_dir() / PREVIEWS_DIR_NAME
    folder.mkdir(exist_ok=True)
    return folder / f"{item_id}-{size}-{mtime_ns}.webp"


def _preview_image(path: str, video: bool, duration_seconds: float | None) -> Image.Image:
    """A imagem da lupa: a foto decodificada, ou o quadro do meio do vídeo."""
    if not video:
        return decode_photo(Path(path)).image
    image = Image.open(io.BytesIO(middle_frame(Path(path), duration_seconds)))
    image.load()
    return image


def _write_preview(target: Path, path: str, video: bool, duration_seconds: float | None) -> None:
    image = _preview_image(path, video, duration_seconds)
    write_thumbnail(target, encode_webp(image, PREVIEW_SIDE, PREVIEW_QUALITY))


def item_preview(
    item_id: int, path: str, *, video: bool = False, duration_seconds: float | None = None
) -> Path:
    """A imagem da lupa: a que já está guardada, ou, se falta, a gerada agora com a foto (ou o
    quadro do meio do vídeo) lida sem alterá-la. O original nunca é servido."""
    info = os.stat(path)
    target = preview_path(item_id, info.st_size, info.st_mtime_ns)
    if not target.is_file():
        _write_preview(target, path, video, duration_seconds)
        # A prévia de uma versão anterior do arquivo sai junto.
        for stale in target.parent.glob(f"{item_id}-*.webp"):
            if stale != target:
                stale.unlink(missing_ok=True)
    return target


def _keyed(folder_name: str, prefix: str, path: str) -> Path:
    """Onde mora a imagem de `path` guardada por caminho: o nome leva o prefixo, o caminho, o
    tamanho e o mtime, então uma mídia que mudou ganha imagem nova e cada prefixo tem o seu
    espaço."""
    info = os.stat(path)
    key = hashlib.sha256(f"{path}|{info.st_size}|{info.st_mtime_ns}".encode()).hexdigest()[:32]
    folder = thumbnails_dir() / folder_name
    folder.mkdir(exist_ok=True)
    return folder / f"{prefix}-{key}.webp"


def _keyed_preview(
    prefix: str, path: str, *, video: bool = False, duration_seconds: float | None = None
) -> Path:
    target = _keyed(PREVIEWS_DIR_NAME, prefix, path)
    if not target.is_file():
        _write_preview(target, path, video, duration_seconds)
    return target


def library_preview(path: str) -> Path:
    """A imagem de 1600 px de uma foto da Biblioteca, pelo caminho: a guardada, ou a gerada agora
    com a foto lida sem alterá-la. O nome leva o caminho, o tamanho e o mtime, como o da
    miniatura."""
    return _keyed_preview("library", path)


def trash_preview(path: str, *, video: bool, duration_seconds: float | None) -> Path:
    """A imagem de 1600 px de uma mídia da lixeira, pelo caminho: a foto, ou o quadro do meio do
    vídeo. A mídia da lixeira é só lida."""
    return _keyed_preview("trash", path, video=video, duration_seconds=duration_seconds)


def trash_video_thumbnail(path: str, duration_seconds: float | None) -> Path:
    """A miniatura do quadro do meio de um vídeo da lixeira, pelo caminho, tamanho e mtime."""
    target = _keyed(ORIGINALS_DIR_NAME, "trash-video", path)
    if not target.is_file():
        image = _preview_image(path, True, duration_seconds)
        write_thumbnail(target, make_thumbnail(image))
    return target
