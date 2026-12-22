"""Rotas da avaliação, sob `/api/evaluation`."""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from .. import config as config_store
from ..api import (
    Catalog,
    get_database,
    get_embedder_loader,
    get_jobs,
    get_transport,
    load_config_or_400,
    load_runnable_config,
    read_library_or_400,
    resolve_model_or_400,
)
from ..catalog import catalog_configured, missing_catalog_message, uses_digikam
from ..classification.group_call import CallOptions
from ..classification.service import PHASE_CLASSIFY
from ..config import AppConfig, ConfigError
from ..jobs import JobRunner, NothingToDo, Prepared
from ..llm import first_embedding_model
from ..similarity.embedder import EmbedderLoader
from ..state import StateDatabase, utc_now
from .cutoffs import GroupingCutoffs, measure_cutoffs
from .discovery import (
    TEXTS,
    DiscoveryError,
    DiscoveryOverview,
    DiscoveryReport,
    DiscoveryRunInfo,
    clean_models,
    export_groups,
    exportable_groups,
    read_filled_csv,
    report_of,
    run_info,
)
from .discovery import make_work as make_discovery_work
from .inbox import count_inbox_photos
from .models import DiscoveryRun, EvalRun
from .sampling import library_groups
from .service import (
    DEFAULT_SAMPLE_SIZE,
    EvalSource,
    NoCandidatesError,
    RunInfo,
    RunReport,
    create_run,
    make_work,
    progress,
    summarize,
)

router = APIRouter(prefix="/api/evaluation", generate_unique_id_function=lambda route: route.name)

Jobs = Annotated[JobRunner, Depends(get_jobs)]
Database = Annotated[StateDatabase, Depends(get_database)]
Transport = Annotated[httpx.BaseTransport | None, Depends(get_transport)]
Embedder = Annotated[EmbedderLoader, Depends(get_embedder_loader)]


def get_clock(request: Request) -> Callable[[], datetime]:
    return request.app.state.clock


Clock = Annotated[Callable[[], datetime], Depends(get_clock)]


# Sem o digiKam, as fotos rotuladas são as da Biblioteca com tag no sidecar: no começo não há
# nenhuma, e medir fica para depois, sem ser um erro.
NO_LABELED_PHOTOS = (
    "Ainda não há fotos rotuladas na Biblioteca para medir o acerto. Elas aparecem quando a "
    "Biblioteca tiver fotos com tags nos sidecars, como as que o Aplicar leva para lá."
)


class EvaluationReadiness(BaseModel):
    # Há como medir agora; falso só sem o digiKam, quando a Biblioteca não tem foto rotulada.
    ready: bool
    # O aviso para mostrar no lugar da medição, quando ela não está pronta.
    message: str | None


class StartRunRequest(BaseModel):
    # Quantos grupos da Biblioteca entram no sorteio.
    sample_size: int = Field(default=DEFAULT_SAMPLE_SIZE, ge=1, le=100_000)
    # Os parâmetros da chamada que esta rodada mede: mídias por mosaico e calendário no pedido.
    mosaic_size: Literal[1, 4, 9] = 9
    use_calendar: bool = True
    # A primeira metade dos grupos (em ordem de tempo) entra como aprovada, com as tags verdadeiras,
    # e só a outra metade é medida.
    simulate_approvals: bool = False


def _run_info(database: StateDatabase, jobs: JobRunner, run_id: int) -> RunInfo:
    with database.session() as session:
        run = session.get(EvalRun, run_id)
        assert run is not None
        return summarize(session, run, queued=jobs.is_queued("evaluation", run_id)).run


@router.post("/runs")
def start_evaluation_run(
    body: StartRunRequest,
    jobs: Jobs,
    database: Database,
    transport: Transport,
    embedder: Embedder,
    catalog: Catalog,
) -> RunInfo:
    """Sorteia a amostra de agora, guarda a rodada e começa a rodá-la em segundo plano."""
    config = load_runnable_config()
    library = read_library_or_400(config, catalog, with_items=True)
    # A rodada guarda o nome resolvido: ela e a retomada usam o mesmo modelo do começo ao fim.
    model = resolve_model_or_400(config, transport)
    with database.session() as session:
        try:
            run = create_run(
                session,
                config,
                library,
                body.sample_size,
                model=model.name,
                options=CallOptions(body.mosaic_size, body.use_calendar),
                simulate_approvals=body.simulate_approvals,
            )
        except NoCandidatesError as error:
            detail = str(error) if uses_digikam(config) else NO_LABELED_PHOTOS
            raise HTTPException(status_code=400, detail=detail) from error
        total = progress(session, run.id).total_media
        run_id = run.id
        similar = run.similar_photos

    source = EvalSource(embedder, library)
    jobs.submit(
        "evaluation",
        lambda: Prepared(
            total=total,
            subject_id=run_id,
            phase=PHASE_CLASSIFY if similar else None,
            work=make_work(
                database,
                run_id,
                timeout=config.model.timeout_seconds,
                transport=transport,
                source=source,
            ),
        ),
        subject_id=run_id,
    )
    return _run_info(database, jobs, run_id)


@router.get("/readiness")
def get_evaluation_readiness(catalog: Catalog) -> EvaluationReadiness:
    """Se há fotos rotuladas para medir. Com o digiKam vale sempre: o banco é a verdade, e o que
    faltar aparece ao começar a rodada."""
    config = load_config_or_400()
    if uses_digikam(config):
        return EvaluationReadiness(ready=True, message=None)
    if not catalog_configured(config):
        return EvaluationReadiness(ready=False, message=missing_catalog_message(config))
    library = read_library_or_400(config, catalog, with_items=True)
    suggestible = [tag.path for tag in library.suggestible_tags]
    if not library_groups(library, suggestible):
        return EvaluationReadiness(ready=False, message=NO_LABELED_PHOTOS)
    return EvaluationReadiness(ready=True, message=None)


@router.get("/runs")
def list_evaluation_runs(jobs: Jobs, database: Database) -> list[RunInfo]:
    with database.session() as session:
        runs = session.scalars(select(EvalRun).order_by(EvalRun.id.desc()))
        return [
            summarize(session, run, queued=jobs.is_queued("evaluation", run.id)).run for run in runs
        ]


@router.get("/grouping-cutoffs")
def get_grouping_cutoffs(database: Database) -> GroupingCutoffs:
    """O teto de cada corte do agrupamento pela imagem, nas mídias da última rodada; só lê."""
    with database.session() as session:
        return measure_cutoffs(session, database)


@router.get("/runs/{run_id}")
def get_evaluation_report(run_id: int, jobs: Jobs, database: Database) -> RunReport:
    """O relatório calculado das linhas de agora: uma rodada em andamento mostra o parcial."""
    try:
        inbox_photos = count_inbox_photos(config_store.load_config().paths.inbox)
    except ConfigError:
        inbox_photos = None
    with database.session() as session:
        run = session.get(EvalRun, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Rodada não encontrada.")
        return summarize(
            session,
            run,
            inbox_photos=inbox_photos,
            queued=jobs.is_queued("evaluation", run_id),
        )


@router.post("/runs/{run_id}/resume")
def resume_evaluation_run(
    run_id: int,
    jobs: Jobs,
    database: Database,
    transport: Transport,
    embedder: Embedder,
    catalog: Catalog,
) -> RunInfo:
    """Continua a rodada só com o que falta, com o modelo e os parâmetros que ela guardou."""
    config = load_runnable_config()
    with database.session() as session:
        run = session.get(EvalRun, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Rodada não encontrada.")
        similar = run.similar_photos
    # A frequência das tags e o índice das fotos parecidas saem da Biblioteca de agora.
    source = EvalSource(embedder, read_library_or_400(config, catalog, with_items=True))

    # O que falta da rodada é o de quando a retomada começa.
    def prepare() -> Prepared:
        with database.session() as session:
            state = progress(session, run_id)
        if state.pending_groups == 0:
            raise NothingToDo("A rodada já processou todos os grupos.")
        return Prepared(
            total=state.total_media,
            done=state.total_media - state.pending_media,
            subject_id=run_id,
            phase=PHASE_CLASSIFY if similar else None,
            work=make_work(
                database,
                run_id,
                timeout=config.model.timeout_seconds,
                transport=transport,
                source=source,
            ),
        )

    jobs.submit("evaluation", prepare, subject_id=run_id)
    return _run_info(database, jobs, run_id)


# A medição da descoberta de categorias.

NO_EMBEDDING_MODEL = (
    "Informe pelo menos um modelo de embedding: a configuração não fixa nenhum e o servidor não "
    "lista nenhum."
)


class DiscoveryExportRequest(BaseModel):
    # A pasta onde o CSV novo é gravado.
    folder: str


class DiscoveryExport(BaseModel):
    # O caminho do CSV gravado e quantos grupos foram nele.
    path: str
    groups: int


class StartDiscoveryRequest(BaseModel):
    # O CSV exportado por esta tela, com a coluna do grupo à mão preenchida.
    csv_path: str
    # Os nomes dos modelos de embedding no servidor; vazio usa o da configuração.
    models: list[str] = Field(default_factory=list)


def _default_embedding_models(
    config: AppConfig, transport: httpx.BaseTransport | None
) -> list[str]:
    """O modelo de embedding da configuração ou, sem ele, o primeiro que o servidor lista."""
    pinned = config.model.embedding_name.strip()
    if pinned:
        return [pinned]
    listed = first_embedding_model(config.model.base_url, transport=transport)
    return [] if listed is None else [listed]


@router.get("/discovery")
def get_discovery_overview(database: Database, transport: Transport) -> DiscoveryOverview:
    """Quantos grupos sem tag o exportar levaria agora e os modelos que a tela sugere; só lê."""
    config = load_config_or_400()
    with database.session() as session:
        exportable = len(exportable_groups(session))
    return DiscoveryOverview(
        exportable=exportable, default_models=_default_embedding_models(config, transport)
    )


@router.post("/discovery/export")
def export_discovery_groups(
    body: DiscoveryExportRequest, database: Database, clock: Clock
) -> DiscoveryExport:
    """Grava os grupos sem tag num CSV novo da pasta escolhida, sem sobrescrever nenhum arquivo."""
    folder = body.folder.strip()
    if not folder:
        raise HTTPException(status_code=400, detail="Escolha a pasta onde gravar o CSV.")
    with database.session() as session:
        try:
            path, groups = export_groups(session, Path(folder), clock())
        except DiscoveryError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
    return DiscoveryExport(path=str(path), groups=groups)


@router.post("/discovery/runs")
def start_discovery_run(
    body: StartDiscoveryRequest, jobs: Jobs, database: Database, transport: Transport
) -> DiscoveryRunInfo:
    """Lê o CSV preenchido, guarda a medição e começa a medi-la em segundo plano."""
    config = load_config_or_400()
    csv_path = body.csv_path.strip()
    if not csv_path:
        raise HTTPException(status_code=400, detail="Escolha o CSV preenchido.")
    try:
        rows = read_filled_csv(Path(csv_path))
    except DiscoveryError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    models = clean_models(body.models) or _default_embedding_models(config, transport)
    if not models:
        raise HTTPException(status_code=400, detail=NO_EMBEDDING_MODEL)
    with database.session() as session:
        run = DiscoveryRun(
            created_at=utc_now(),
            csv_path=csv_path,
            base_url=config.model.base_url,
            models=models,
            rows=[
                {
                    "group_id": row.group_id,
                    "description": row.description,
                    "ideal_tag": row.ideal_tag,
                    "manual_group": row.manual_group,
                }
                for row in rows
            ],
        )
        session.add(run)
        session.commit()
        run_id = run.id
    total = len(models) * len(TEXTS)
    jobs.submit(
        "discovery_eval",
        lambda: Prepared(
            total=total,
            subject_id=run_id,
            work=make_discovery_work(
                database, run_id, timeout=config.model.timeout_seconds, transport=transport
            ),
        ),
        subject_id=run_id,
    )
    with database.session() as session:
        saved = session.get(DiscoveryRun, run_id)
        assert saved is not None
        return run_info(session, saved, queued=jobs.is_queued("discovery_eval", run_id))


@router.get("/discovery/runs")
def list_discovery_runs(jobs: Jobs, database: Database) -> list[DiscoveryRunInfo]:
    with database.session() as session:
        runs = session.scalars(select(DiscoveryRun).order_by(DiscoveryRun.id.desc()))
        return [
            run_info(session, run, queued=jobs.is_queued("discovery_eval", run.id)) for run in runs
        ]


@router.get("/discovery/runs/{run_id}")
def get_discovery_report(run_id: int, jobs: Jobs, database: Database) -> DiscoveryReport:
    """O resultado de cada modelo e texto já medido; uma medição em andamento mostra o parcial."""
    with database.session() as session:
        run = session.get(DiscoveryRun, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Medição não encontrada.")
        return report_of(session, run, queued=jobs.is_queued("discovery_eval", run_id))
