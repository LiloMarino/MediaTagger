"""Rotas da API, todas sob `/api`."""

import sqlite3
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from pydantic import BaseModel

from . import config as config_store
from . import llm
from .browse import BrowseError, BrowseKind, BrowseListing, list_directory
from .config import DEFAULT_PROMPT, AppConfig, ConfigError
from .diagnostics import DiagnosticsReport, run_diagnostics
from .digikam.db import read_library
from .digikamrc import read_database_file
from .media import MediaError, jpeg_data_url, prepare_image

# O operation_id é o nome da função: ele vira o nome estável no schema.d.ts.
router = APIRouter(prefix="/api", generate_unique_id_function=lambda route: route.name)


class ConfigResponse(BaseModel):
    config: AppConfig
    # Falso na primeira vez: ainda não há config.toml, e o banco vem do digikamrc.
    saved: bool
    # As raízes da coleção do digiKam que se resolvem em pasta, quando a Biblioteca está vazia.
    library_options: list[str]
    # O prompt de fábrica, para o botão que volta ao padrão.
    default_prompt: str


class ModelsResponse(BaseModel):
    models: list[str]
    # Preenchido quando o servidor do modelo não respondeu.
    error: str | None = None


class HealthResponse(BaseModel):
    status: str


class ClassifyTestResponse(BaseModel):
    model: str
    # A imagem reduzida que o modelo viu, em data URL: o WebView2 não mostra HEIC.
    preview: str
    classification: llm.Classification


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
    return ConfigResponse(
        config=config, saved=saved, library_options=options, default_prompt=DEFAULT_PROMPT
    )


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
    return ConfigResponse(
        config=config, saved=True, library_options=[], default_prompt=DEFAULT_PROMPT
    )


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


@router.post("/classify/test")
def classify_test_photo(
    file: UploadFile, transport: Annotated[httpx.BaseTransport | None, Depends(get_transport)]
) -> ClassifyTestResponse:
    """Classifica a foto enviada com a configuração atual e a árvore de tags de agora."""
    try:
        config = config_store.load_config()
    except ConfigError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if not config.model.name.strip():
        raise HTTPException(status_code=400, detail="Escolha o modelo na Configuração.")
    if not config.digikam.database.strip():
        raise HTTPException(status_code=400, detail="Escolha o banco do digiKam na Configuração.")

    # O snapshot novo faz uma tag criada agora no digiKam entrar na lista.
    try:
        library = read_library(Path(config.digikam.database), with_items=False)
    except (sqlite3.Error, OSError) as error:
        raise HTTPException(
            status_code=400, detail=f"Não foi possível ler o banco do digiKam: {error}."
        ) from error
    try:
        image_jpeg = prepare_image(file.file, config.model.max_side)
    except MediaError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    classification = llm.classify_image(
        config.model.base_url,
        model=config.model.name,
        prompt=config.model.prompt,
        tag_paths=[tag.path for tag in library.suggestible_tags],
        image_jpeg=image_jpeg,
        timeout=config.model.timeout_seconds,
        transport=transport,
    )
    return ClassifyTestResponse(
        model=config.model.name, preview=jpeg_data_url(image_jpeg), classification=classification
    )
