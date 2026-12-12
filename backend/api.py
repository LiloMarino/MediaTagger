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
from .digikam.db import DigikamLibrary, collection_roots, read_library
from .digikamrc import read_database_file
from .jobs import JobInfo, JobRunner
from .media import MediaError, jpeg_data_url, prepare_image
from .state import StateDatabase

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


def get_jobs(request: Request) -> JobRunner:
    return request.app.state.jobs


def get_database(request: Request) -> StateDatabase:
    return request.app.state.database


def load_config_or_400() -> AppConfig:
    try:
        return config_store.load_config()
    except ConfigError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


def load_runnable_config() -> AppConfig:
    """A configuração com o que uma chamada ao modelo precisa; 400 com o que falta."""
    config = load_config_or_400()
    if not config.digikam.database.strip():
        raise HTTPException(status_code=400, detail="Escolha o banco do digiKam na Configuração.")
    return config


def resolve_model_or_400(
    config: AppConfig, transport: httpx.BaseTransport | None
) -> llm.ResolvedModel:
    """O modelo da chamada, fixado ou carregado no servidor; 400 com o que fazer quando não há."""
    try:
        return llm.resolve_model(config.model.base_url, config.model.name, transport=transport)
    except llm.LlmError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


def read_library_or_400(config: AppConfig, *, with_items: bool) -> DigikamLibrary:
    """O snapshot novo do banco do digiKam, de onde uma tag criada agora também entra."""
    try:
        return read_library(Path(config.digikam.database), with_items=with_items)
    except (sqlite3.Error, OSError) as error:
        raise HTTPException(
            status_code=400, detail=f"Não foi possível ler o banco do digiKam: {error}."
        ) from error


@router.get("/health")
def get_health() -> HealthResponse:
    return HealthResponse(status="ok")


def readable_collection_roots(database: str) -> list[str]:
    """As pastas das raízes da coleção, lidas do banco; vazio se o banco não abre."""
    if not database.strip():
        return []
    try:
        return collection_roots(Path(database))
    except (sqlite3.Error, OSError):
        return []


def with_library_suggestion(config: AppConfig, saved: bool) -> ConfigResponse:
    """Com a Biblioteca vazia, as raízes da coleção viram opções; uma raiz só já vem preenchida."""
    options = (
        [] if config.paths.library.strip() else readable_collection_roots(config.digikam.database)
    )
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


@router.get("/model")
def get_model_in_use(
    transport: Annotated[httpx.BaseTransport | None, Depends(get_transport)],
) -> llm.ResolvedModel:
    """O modelo que a próxima chamada usa e de onde ele vem."""
    return resolve_model_or_400(load_config_or_400(), transport)


@router.get("/diagnostics")
def get_diagnostics(
    transport: Annotated[httpx.BaseTransport | None, Depends(get_transport)],
) -> DiagnosticsReport:
    return run_diagnostics(transport)


@router.get("/diagnostics/quick")
def get_quick_diagnostics(
    transport: Annotated[httpx.BaseTransport | None, Depends(get_transport)],
) -> DiagnosticsReport:
    """O diagnóstico sem a prova da imagem no modelo, que pode levar até 120 s: serve à decisão
    da tela de abertura."""
    return run_diagnostics(transport, probe_model=False)


@router.get("/jobs/current")
def get_current_job(jobs: Annotated[JobRunner, Depends(get_jobs)]) -> JobInfo | None:
    """O trabalho em andamento, ou `None`."""
    job = jobs.current()
    return None if job is None else JobInfo.model_validate(job)


@router.post("/jobs/stop")
def stop_job(jobs: Annotated[JobRunner, Depends(get_jobs)]) -> JobInfo | None:
    """Pede a parada do trabalho em andamento, que termina depois da foto em curso."""
    jobs.request_stop()
    return get_current_job(jobs)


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
    config = load_runnable_config()
    library = read_library_or_400(config, with_items=False)
    try:
        image_jpeg = prepare_image(file.file, config.model.max_side)
    except MediaError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    model = resolve_model_or_400(config, transport)

    classification = llm.classify_image(
        config.model.base_url,
        model=model.name,
        prompt=config.model.prompt,
        tag_paths=[tag.path for tag in library.suggestible_tags],
        image_jpeg=image_jpeg,
        timeout=config.model.timeout_seconds,
        transport=transport,
    )
    return ClassifyTestResponse(
        model=model.name, preview=jpeg_data_url(image_jpeg), classification=classification
    )
