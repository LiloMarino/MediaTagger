"""Rotas da API, todas sob `/api`."""

import sqlite3
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from . import config as config_store
from . import llm
from .browse import BrowseError, BrowseKind, BrowseListing, list_directory
from .config import AppConfig, ConfigError
from .diagnostics import DiagnosticsReport, run_diagnostics
from .digikam.db import read_library
from .digikamrc import read_database_file

# O operation_id é o nome da função: ele vira o nome estável no schema.d.ts.
router = APIRouter(prefix="/api", generate_unique_id_function=lambda route: route.name)


class ConfigResponse(BaseModel):
    config: AppConfig
    # Falso na primeira vez: ainda não há config.toml, e o banco vem do digikamrc.
    saved: bool
    # As raízes da coleção do digiKam que se resolvem em pasta, quando a Biblioteca está vazia.
    library_options: list[str]


class ModelsResponse(BaseModel):
    models: list[str]
    # Preenchido quando o servidor do modelo não respondeu.
    error: str | None = None


class HealthResponse(BaseModel):
    status: str


def get_transport(request: Request) -> httpx.BaseTransport | None:
    return request.app.state.transport


@router.get("/health")
def get_health() -> HealthResponse:
    return HealthResponse(status="ok")


def collection_roots(database: str) -> list[str]:
    """As pastas das raízes da coleção, lidas do banco; vazio se o banco não abre."""
    if not database.strip():
        return []
    try:
        library = read_library(Path(database), with_items=False)
    except (sqlite3.Error, OSError):
        return []
    return [str(root.path) for root in library.roots if root.path is not None]


def with_library_suggestion(config: AppConfig, saved: bool) -> ConfigResponse:
    """Com a Biblioteca vazia, as raízes da coleção viram opções; uma raiz só já vem preenchida."""
    options = [] if config.paths.library.strip() else collection_roots(config.digikam.database)
    if len(options) == 1:
        config.paths.library = options[0]
    return ConfigResponse(config=config, saved=saved, library_options=options)


@router.get("/config")
def get_config() -> ConfigResponse:
    if config_store.config_exists():
        try:
            return with_library_suggestion(config_store.load_config(), saved=True)
        except ConfigError:
            pass
    config = AppConfig()
    config.digikam.database = read_database_file()
    return with_library_suggestion(config, saved=False)


@router.put("/config")
def put_config(config: AppConfig) -> ConfigResponse:
    config_store.save_config(config)
    return ConfigResponse(config=config, saved=True, library_options=[])


@router.get("/models")
def get_models(
    base_url: str, transport: Annotated[httpx.BaseTransport | None, Depends(get_transport)]
) -> ModelsResponse:
    try:
        return ModelsResponse(models=llm.list_models(base_url, transport=transport))
    except llm.LlmError as error:
        return ModelsResponse(models=[], error=str(error))


@router.get("/diagnostics")
def get_diagnostics(
    transport: Annotated[httpx.BaseTransport | None, Depends(get_transport)],
) -> DiagnosticsReport:
    return run_diagnostics(transport)


@router.get("/browse")
def browse_path(
    path: str = "", kind: BrowseKind = "folder", extension: str | None = None
) -> BrowseListing:
    try:
        return list_directory(path, kind, extension)
    except BrowseError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
