"""Quantas fotos há na pasta de entrada: a base da projeção de tempo."""

import os
from pathlib import Path

# Os formatos que a classificação abre como imagem (Pillow e HEIC); vídeo fica de fora.
PHOTO_EXTENSIONS = frozenset(
    {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
)


def count_inbox_photos(inbox: str) -> int | None:
    """As fotos da pasta e das subpastas, ou `None` quando a pasta não está configurada."""
    if not inbox.strip() or not Path(inbox).is_dir():
        return None
    return sum(
        1
        for _, _, names in os.walk(inbox)
        for name in names
        if os.path.splitext(name)[1].lower() in PHOTO_EXTENSIONS
    )
