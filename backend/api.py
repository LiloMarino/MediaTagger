"""Rotas da API, todas sob `/api`."""

import io
import sqlite3
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal, cast

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError
from pydantic_core import ErrorDetails

from . import config as config_store
from . import llm
from .browse import BrowseError, BrowseKind, BrowseListing, list_directory
from .catalog import (
    CatalogError,
    catalog_configured,
    library_source,
    missing_catalog_message,
    uses_digikam,
)
from .classification.calendar import CalendarEntry, CalendarIndex
from .classification.events_branch import deduce_events_branch
from .classification.evidence import build_candidates
from .classification.group_call import (
    DEFAULT_OPTIONS,
    GroupRequest,
    ModelSettings,
    NewTag,
    TagChoices,
    ask_group,
)
from .config import AppConfig, ConfigError
from .diagnostics import DiagnosticsReport, run_diagnostics
from .digikam.db import DigikamLibrary, collection_roots
from .digikamrc import read_database_file
from .inventory.photo import read_exif_date
from .jobs import JobInfo, JobRunner, JobsOverview, PreviewChanged
from .media import MediaError, jpeg_data_url, prepare_image
from .similarity.embedder import EmbedderLoader
from .similarity.index import Votes
from .state import StateDatabase
from .xmp import Runner

# O operation_id é o nome da função: ele vira o nome estável no schema.d.ts.
router = APIRouter(prefix="/api", generate_unique_id_function=lambda route: route.name)


class ConfigResponse(BaseModel):
    config: AppConfig
    # Falso na primeira vez: ainda não há config.toml, e o banco vem do digikamrc.
    saved: bool
    # As raízes da coleção do digiKam que se resolvem em pasta, quando a Biblioteca está vazia.
    library_options: list[str]


class ConfigPatch(BaseModel):
    # A chave no formato `secao.campo` e o valor novo dela; o resto da configuração fica como está.
    key: str
    value: Any


class ConfigPatchRejected(BaseModel):
    """A resposta 422 do `PATCH`: a mensagem para mostrar ao lado do campo e a chave dele."""

    detail: str
    field: str


class ModelsResponse(BaseModel):
    models: list[str]
    # Preenchido quando o servidor do modelo não respondeu.
    error: str | None = None


class HealthResponse(BaseModel):
    status: str


class ClassifyTestAnswer(BaseModel):
    """A resposta do modelo sobre a foto, como a de um grupo de uma mídia."""

    kind: Literal["suggestion"]
    # A tag da lista; nula em "nova" e em "nenhuma destas".
    tag: str | None
    # A tag que o modelo daria sem lista nenhuma.
    ideal_tag: str | None
    new_tag: NewTag | None
    description: str
    # O calendário que o pedido levou: vazio sem data no EXIF da foto.
    calendar: list[CalendarEntry]


class ClassifyTestResponse(BaseModel):
    model: str
    # A imagem reduzida que o modelo viu, em data URL: o WebView2 não mostra HEIC.
    preview: str
    # Duração da chamada ao modelo, incluindo a espera por ele.
    seconds: float
    outcome: Annotated[ClassifyTestAnswer | llm.Failure, Field(discriminator="kind")]


def get_transport(request: Request) -> httpx.BaseTransport | None:
    return request.app.state.transport


def get_embedder_loader(request: Request) -> EmbedderLoader:
    return request.app.state.embedder_loader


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
    if not catalog_configured(config):
        raise HTTPException(status_code=400, detail=missing_catalog_message(config))
    return config


def resolve_model_or_400(
    config: AppConfig, transport: httpx.BaseTransport | None, *, name: str | None = None
) -> llm.ResolvedModel:
    """O modelo da chamada, fixado ou carregado no servidor; 400 com o que fazer quando não há. O
    `name` fixa outro modelo do mesmo servidor no lugar do principal."""
    try:
        return llm.resolve_model(
            config.model.base_url,
            config.model.name if name is None else name,
            transport=transport,
        )
    except llm.LlmError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@dataclass(frozen=True)
class CatalogReader:
    """O que a leitura do catálogo precisa além da configuração: o banco do estado (o cache e a
    lista de tags do modo sem o digiKam) e o exiftool (os sidecars)."""

    database: StateDatabase
    runner: Runner


def get_catalog(request: Request) -> CatalogReader:
    return CatalogReader(request.app.state.database, request.app.state.exiftool)


Catalog = Annotated[CatalogReader, Depends(get_catalog)]


def read_library_or_400(
    config: AppConfig, catalog: CatalogReader, *, with_items: bool
) -> DigikamLibrary:
    """O catálogo de agora, conforme o modo: o snapshot novo do banco do digiKam ou as pastas da
    Biblioteca; 400 com o motivo quando não dá para ler."""
    try:
        return library_source(config, catalog.database, catalog.runner, with_items=with_items)
    except CatalogError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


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
        []
        if config.paths.library.strip() or not uses_digikam(config)
        else readable_collection_roots(config.digikam.database)
    )
    if len(options) == 1:
        config.paths.library = options[0]
    return ConfigResponse(config=config, saved=saved, library_options=options)


def effective_config() -> tuple[AppConfig, bool]:
    """A configuração salva e `True`; sem `config.toml` legível, a de primeira vez (com o banco do
    `digikamrc`) e `False`."""
    if config_store.config_exists():
        try:
            return config_store.load_config(), True
        except ConfigError:
            pass
    config = AppConfig()
    config.digikam.database = read_database_file()
    return config, False


@router.get("/config")
def get_config() -> ConfigResponse:
    config, saved = effective_config()
    return with_library_suggestion(config, saved=saved)


# Cada PATCH lê, muda uma chave e grava: dois ao mesmo tempo gravariam um por cima do outro.
config_write_lock = threading.Lock()


def describe_validation_error(error: ErrorDetails) -> str:
    """A mensagem em português do primeiro erro de validação; os tipos sem texto próprio ficam
    com o do Pydantic."""
    context = error.get("ctx", {})
    match error["type"]:
        case "greater_than_equal":
            return f"O valor mínimo é {context['ge']:g}."
        case "less_than_equal":
            return f"O valor máximo é {context['le']:g}."
        case "greater_than":
            return f"O valor precisa ser maior que {context['gt']:g}."
        case "int_parsing" | "int_type" | "float_parsing" | "float_type":
            return "Informe um número."
        case "int_from_float":
            return "Informe um número inteiro."
        case "string_type":
            return "Informe um texto."
        case "string_pattern_mismatch":
            return "Informe o horário no formato HH:MM."
        case _:
            return error["msg"]


@router.patch(
    "/config", response_model=ConfigResponse, responses={422: {"model": ConfigPatchRejected}}
)
def patch_config(patch: ConfigPatch) -> ConfigResponse | JSONResponse:
    """Muda só a chave pedida e grava a configuração inteira; o valor que ela não aceita volta em
    422 com a mensagem e o campo, e o arquivo fica como estava."""
    with config_write_lock:
        current = with_library_suggestion(effective_config()[0], saved=True).config
        try:
            changed = config_store.patch_config(current, patch.key, patch.value)
        except KeyError:
            rejected = ConfigPatchRejected(
                detail=f"A chave de configuração {patch.key} não existe.", field=patch.key
            )
            return JSONResponse(rejected.model_dump(), status_code=422)
        except ValidationError as error:
            first = error.errors()[0]
            rejected = ConfigPatchRejected(
                detail=describe_validation_error(first),
                field=".".join(str(part) for part in first["loc"]),
            )
            return JSONResponse(rejected.model_dump(), status_code=422)
        config_store.save_config(changed)
    return with_library_suggestion(changed, saved=True)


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


@router.get("/jobs")
def get_jobs_overview(jobs: Annotated[JobRunner, Depends(get_jobs)]) -> JobsOverview:
    """A tarefa que roda, a fila na ordem e as últimas que terminaram nesta sessão."""
    return jobs.overview()


@router.get("/jobs/current")
def get_current_job(jobs: Annotated[JobRunner, Depends(get_jobs)]) -> JobInfo | None:
    """O trabalho em andamento, ou `None`."""
    job = jobs.current()
    return None if job is None else jobs.describe(job)


@router.post("/jobs/stop")
def stop_job(jobs: Annotated[JobRunner, Depends(get_jobs)]) -> JobInfo | None:
    """Pede a parada do trabalho em andamento, que termina depois da foto em curso."""
    jobs.request_stop()
    return get_current_job(jobs)


@router.delete("/jobs/queue/{queue_id}")
def remove_queued_job(queue_id: int, jobs: Annotated[JobRunner, Depends(get_jobs)]) -> JobsOverview:
    """Tira uma tarefa da fila, antes de ela começar."""
    if not jobs.remove_queued(queue_id):
        raise HTTPException(status_code=404, detail="A tarefa já saiu da fila.")
    return jobs.overview()


def preview_changed_response(changed: PreviewChanged) -> JSONResponse:
    """A 409 de uma prévia que deixou de valer, com a prévia nova no corpo."""
    return JSONResponse(changed.response.model_dump(mode="json"), status_code=409)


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
    file: UploadFile,
    transport: Annotated[httpx.BaseTransport | None, Depends(get_transport)],
    catalog: Catalog,
) -> ClassifyTestResponse:
    """Faz a pergunta do lote com a foto enviada como um grupo de uma mídia, com a configuração
    atual, a árvore de tags de agora e o calendário da data do EXIF."""
    config = load_runnable_config()
    library = read_library_or_400(config, catalog, with_items=True)
    data = file.file.read()
    try:
        image_jpeg = prepare_image(io.BytesIO(data), config.model.max_side)
    except MediaError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    taken_at = read_exif_date(io.BytesIO(data))
    model = resolve_model_or_400(config, transport)

    branch = deduce_events_branch(config.classification.events_branch, library).effective
    calendar = CalendarIndex.build(library.items, branch).for_span(taken_at, taken_at)
    # A imagem já reduzida e na orientação certa vai para uma pasta temporária, de onde o mosaico
    # a lê.
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "photo.jpg"
        source.write_bytes(image_jpeg)
        result = ask_group(
            GroupRequest(
                sources=[source],
                starts_at=taken_at,
                ends_at=taken_at,
                candidates=build_candidates(Votes(), calendar, {}),
            ),
            TagChoices(
                [tag.path for tag in library.suggestible_tags],
                [tag.path for tag in library.branch_tags],
                [tag.path for tag in library.tags],
            ),
            ModelSettings(
                config.model.base_url,
                model.name,
                config.model.max_side,
                config.model.timeout_seconds,
            ),
            DEFAULT_OPTIONS,
            transport,
        )
    outcome: ClassifyTestAnswer | llm.Failure
    if result.answer is None:
        outcome = cast(llm.Failure, result.failure)
    else:
        outcome = ClassifyTestAnswer(
            kind="suggestion",
            tag=result.answer.tag,
            ideal_tag=result.answer.ideal_tag,
            new_tag=result.answer.new_tag,
            description=result.answer.description,
            calendar=calendar if DEFAULT_OPTIONS.use_calendar else [],
        )
    return ClassifyTestResponse(
        model=model.name,
        preview=jpeg_data_url(image_jpeg),
        seconds=result.seconds,
        outcome=outcome,
    )
