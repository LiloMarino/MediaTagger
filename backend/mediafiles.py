"""O que é mídia e o que se pula ao percorrer uma pasta de origem: a regra única do inventário e
da contagem da Avaliação."""

import os
import stat
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

MediaKind = Literal["photo", "video", "other"]

# Os formatos que a classificação abre como imagem (Pillow e HEIC).
PHOTO_EXTENSIONS = frozenset(
    {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
)
VIDEO_EXTENSIONS = frozenset(
    {
        ".mp4",
        ".mov",
        ".m4v",
        ".avi",
        ".mkv",
        ".3gp",
        ".webm",
        ".mts",
        ".m2ts",
        ".wmv",
        ".mpg",
        ".mpeg",
    }
)
# O Syncthing grava a transferência em andamento num arquivo com este prefixo.
SYNCTHING_TEMP_PREFIX = "~syncthing~"


@dataclass(frozen=True)
class SourceFile:
    """Um arquivo visível da pasta de origem, com o que o inventário compara na retomada."""

    path: str
    size: int
    mtime_ns: int
    kind: MediaKind


def relative_to_inbox(path: str, inbox: str) -> str:
    """O caminho a partir da pasta de entrada; fora dela, o caminho inteiro."""
    try:
        return str(Path(path).relative_to(os.path.normpath(inbox)))
    except ValueError:
        return path


def media_kind(name: str) -> MediaKind:
    extension = os.path.splitext(name)[1].lower()
    if extension in PHOTO_EXTENSIONS:
        return "photo"
    if extension in VIDEO_EXTENSIONS:
        return "video"
    return "other"


def _is_skipped(entry: os.DirEntry[str], info: os.stat_result) -> bool:
    """Pasta ou arquivo oculto (nome com ponto, como `.stfolder` e `.stversions` do Syncthing, ou
    o atributo de oculto do Windows) e o temporário do Syncthing."""
    if entry.name.startswith((".", SYNCTHING_TEMP_PREFIX)):
        return True
    return bool(getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_HIDDEN)


def iter_source_files(root: str) -> Iterator[SourceFile]:
    """Os arquivos visíveis de `root` e das subpastas, em ordem de nome. Só lê: a pasta de origem
    nunca é alterada. Uma subpasta ilegível é pulada, e um atalho para pasta (link simbólico ou
    junção do Windows) não é seguido: cada arquivo aparece uma vez só."""
    try:
        with os.scandir(root) as scanner:
            entries = sorted(scanner, key=lambda entry: entry.name)
    except OSError:
        return
    for entry in entries:
        try:
            if entry.is_junction():
                continue
            info = entry.stat()
            if _is_skipped(entry, info):
                continue
            if entry.is_dir(follow_symlinks=False):
                yield from iter_source_files(entry.path)
            elif entry.is_file():
                yield SourceFile(entry.path, info.st_size, info.st_mtime_ns, media_kind(entry.name))
        except OSError:
            continue
