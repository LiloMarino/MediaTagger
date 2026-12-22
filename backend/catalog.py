"""De onde vem o catálogo da Biblioteca (as tags e as mídias rotuladas), conforme o modo: o banco do
digiKam ou as pastas com os sidecars. O resto do app consome o mesmo `DigikamLibrary` nos dois."""

import sqlite3
from pathlib import Path

from .config import AppConfig
from .digikam.db import DigikamLibrary, read_library
from .folders.catalog import read_folder_library
from .state import StateDatabase
from .xmp import Runner, XmpError


class CatalogError(Exception):
    """O catálogo não pôde ser lido; a mensagem é o que mostrar."""


def uses_digikam(config: AppConfig) -> bool:
    return config.library.mode == "digikam"


def catalog_configured(config: AppConfig) -> bool:
    """O modo tem de onde ler o catálogo: o banco do digiKam, ou a Biblioteca sem ele."""
    if uses_digikam(config):
        return bool(config.digikam.database.strip())
    return bool(config.paths.library.strip())


def missing_catalog_message(config: AppConfig) -> str:
    if uses_digikam(config):
        return "Escolha o banco do digiKam na Configuração."
    return "Escolha a Biblioteca na Configuração."


def library_source(
    config: AppConfig, database: StateDatabase, runner: Runner, *, with_items: bool = True
) -> DigikamLibrary:
    """O catálogo de agora: com o digiKam, um snapshot novo do banco, de onde uma tag criada agora
    também entra; sem ele, as pastas da Biblioteca e a lista de tags do app. `CatalogError` com o
    motivo quando não dá para ler."""
    if uses_digikam(config):
        try:
            return read_library(Path(config.digikam.database), with_items=with_items)
        except (sqlite3.Error, OSError) as error:
            raise CatalogError(f"Não foi possível ler o banco do digiKam: {error}.") from error
    if not config.paths.library.strip():
        raise CatalogError(missing_catalog_message(config))
    try:
        return read_folder_library(database, runner, config.paths.library, with_items=with_items)
    except (XmpError, OSError) as error:
        raise CatalogError(f"Não foi possível ler os sidecars da Biblioteca: {error}") from error
