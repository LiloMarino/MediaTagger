"""Onde ficam o exiftool e o ffmpeg: ao lado do executável do app, na pasta `tools/`, e depois no
PATH. Rodando pelo código, só o PATH vale."""

import shutil
import sys
from pathlib import Path

TOOLS_FOLDER = "tools"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def find_tool(name: str) -> str | None:
    """O caminho do programa `name`, ou `None` quando nenhum dos lugares o tem."""
    if is_frozen():
        bundled = Path(sys.executable).parent / TOOLS_FOLDER / f"{name}.exe"
        if bundled.is_file():
            return str(bundled)
    return shutil.which(name)


def searched_places() -> str:
    """Os lugares onde `find_tool` procura, para as mensagens de programa ausente."""
    if is_frozen():
        return f"ao lado do executável (pasta {TOOLS_FOLDER}) e no PATH"
    return "no PATH"
