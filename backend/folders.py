"""As pastas de destino que ficam fora da coleção (duplicatas e rejeitadas): a conferência que
vale para as duas."""

import os
import sqlite3
from pathlib import Path

from .config import AppConfig
from .digikam.db import collection_roots


class DestinationFolderError(Exception):
    """A pasta de destino não serve; a mensagem é o motivo que a tela mostra."""


def _nested(first: str, second: str) -> bool:
    """`first` é `second` ou está dentro dele."""
    try:
        return os.path.commonpath([first, second]) == second
    except ValueError:
        return False


def _overlap(first: str, second: str) -> bool:
    return _nested(first, second) or _nested(second, first)


def normalized(path: str) -> str:
    return os.path.normcase(os.path.realpath(path))


def is_within(path: str, folder: str) -> bool:
    """`path` é `folder` ou está dentro dele, comparados sem diferença de caixa e com os links
    resolvidos."""
    return _nested(normalized(path), normalized(folder))


def resolve_destination_folder(config: AppConfig, configured: str, name: str) -> str:
    """A pasta `configured` (`name` é "de duplicatas" ou "de rejeitadas"), conferida: fora da
    entrada, da Biblioteca e de toda raiz da coleção do digiKam (a pasta e as outras não se
    contêm)."""
    if not configured.strip():
        raise DestinationFolderError(f"Escolha a pasta {name} na Configuração.")
    folder = os.path.normpath(configured.strip())
    target = normalized(folder)

    protected = [("a pasta de entrada", config.paths.inbox), ("a Biblioteca", config.paths.library)]
    if config.digikam.database.strip():
        try:
            roots = collection_roots(Path(config.digikam.database))
        except (sqlite3.Error, OSError) as error:
            raise DestinationFolderError(
                f"Não foi possível ler o banco do digiKam para conferir a pasta {name}: {error}."
            ) from error
        protected += [("uma raiz da coleção do digiKam", root) for root in roots]
    for label, other in protected:
        if other.strip() and _overlap(target, normalized(other)):
            raise DestinationFolderError(
                f"A pasta {name} precisa ficar fora de {label}: ela não pode estar "
                "dentro dela nem conter ela."
            )
    return folder
