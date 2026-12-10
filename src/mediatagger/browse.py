"""Navegador de pastas do disco, só leitura, para os campos de caminho da interface."""

import os
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

BrowseKind = Literal["folder", "file"]


class BrowseError(Exception):
    """Não foi possível listar o caminho pedido; a mensagem é para quem usa o app."""


class BrowseEntry(BaseModel):
    name: str
    path: str
    is_dir: bool


class BrowseListing(BaseModel):
    # Vazio é a raiz: a lista dos discos.
    path: str
    # `None` na raiz; no topo de um disco, o pai é a raiz (string vazia).
    parent: str | None
    entries: list[BrowseEntry]


def _roots() -> list[BrowseEntry]:
    if sys.platform == "win32":
        drives = os.listdrives()
    else:
        drives = ["/"]
    return [BrowseEntry(name=drive, path=drive, is_dir=True) for drive in drives]


def _normalize_extension(extension: str | None) -> str | None:
    if not extension:
        return None
    return "." + extension.lower().lstrip(".")


def list_directory(
    path: str, kind: BrowseKind = "folder", extension: str | None = None
) -> BrowseListing:
    """Lista os discos (`path` vazio) ou o conteúdo de uma pasta: subpastas e, no modo
    arquivo, os arquivos com a extensão pedida."""
    if not path:
        return BrowseListing(path="", parent=None, entries=_roots())

    folder = Path(path)
    if not folder.is_dir():
        raise BrowseError(f"A pasta {path} não existe.")
    wanted_extension = _normalize_extension(extension)

    entries: list[BrowseEntry] = []
    try:
        with os.scandir(folder) as scanner:
            for item in scanner:
                try:
                    is_dir = item.is_dir()
                except OSError:
                    continue
                if not is_dir:
                    if kind != "file":
                        continue
                    if wanted_extension and Path(item.name).suffix.lower() != wanted_extension:
                        continue
                entries.append(BrowseEntry(name=item.name, path=item.path, is_dir=is_dir))
    except OSError as error:
        raise BrowseError(f"Sem permissão para listar {path}.") from error

    entries.sort(key=lambda entry: (not entry.is_dir, entry.name.casefold()))
    parent = "" if folder.parent == folder else str(folder.parent)
    return BrowseListing(path=str(folder), parent=parent, entries=entries)
