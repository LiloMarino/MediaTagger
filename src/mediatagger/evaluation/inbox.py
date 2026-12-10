"""Quantas fotos há na pasta de entrada: a base da projeção de tempo."""

from pathlib import Path

from ..mediafiles import iter_source_files


def count_inbox_photos(inbox: str) -> int | None:
    """As fotos da pasta e das subpastas, ou `None` quando a pasta não está configurada."""
    if not inbox.strip() or not Path(inbox).is_dir():
        return None
    return sum(1 for file in iter_source_files(inbox) if file.kind == "photo")
