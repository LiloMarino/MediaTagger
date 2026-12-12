"""Rotas da avaliação, sob `/api/evaluation`."""

from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from .. import config as config_store
from ..api import (
    get_database,
    get_jobs,
    get_transport,
    load_config_or_400,
    load_runnable_config,
    read_library_or_400,
    resolve_model_or_400,
)
from ..config import ConfigError
from ..jobs import JobRunner, NothingToDo, Prepared
from ..state import StateDatabase
from .inbox import count_inbox_photos
from .models import EvalRun
from .service import (
    DEFAULT_SAMPLE_SIZE,
    NoCandidatesError,
    RunInfo,
    RunReport,
    create_run,
    item_total,
    make_work,
    pending_count,
    summarize,
)

router = APIRouter(prefix="/api/evaluation", generate_unique_id_function=lambda route: route.name)

Jobs = Annotated[JobRunner, Depends(get_jobs)]
Database = Annotated[StateDatabase, Depends(get_database)]
Transport = Annotated[httpx.BaseTransport | None, Depends(get_transport)]


class StartRunRequest(BaseModel):
    sample_size: int = Field(default=DEFAULT_SAMPLE_SIZE, ge=1, le=100_000)


def _run_info(database: StateDatabase, jobs: JobRunner, run_id: int) -> RunInfo:
    with database.session() as session:
        run = session.get(EvalRun, run_id)
        assert run is not None
        return summarize(session, run, queued=jobs.is_queued("evaluation", run_id)).run


@router.post("/runs")
def start_evaluation_run(
    body: StartRunRequest, jobs: Jobs, database: Database, transport: Transport
) -> RunInfo:
    """Sorteia a amostra de agora, guarda a rodada e começa a rodá-la em segundo plano."""
    config = load_runnable_config()
    library = read_library_or_400(config, with_items=True)
    # A rodada guarda o nome resolvido: ela e a retomada usam o mesmo modelo do começo ao fim.
    model = resolve_model_or_400(config, transport)
    with database.session() as session:
        try:
            run = create_run(session, config, library, body.sample_size, model=model.name)
        except NoCandidatesError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        total = item_total(session, run.id)
        run_id = run.id

    jobs.submit(
        "evaluation",
        lambda: Prepared(
            total=total,
            subject_id=run_id,
            work=make_work(
                database, run_id, timeout=config.model.timeout_seconds, transport=transport
            ),
        ),
        subject_id=run_id,
    )
    return _run_info(database, jobs, run_id)


@router.get("/runs")
def list_evaluation_runs(jobs: Jobs, database: Database) -> list[RunInfo]:
    with database.session() as session:
        runs = session.scalars(select(EvalRun).order_by(EvalRun.id.desc()))
        return [
            summarize(session, run, queued=jobs.is_queued("evaluation", run.id)).run for run in runs
        ]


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
    run_id: int, jobs: Jobs, database: Database, transport: Transport
) -> RunInfo:
    """Continua a rodada só com o que falta, com o modelo e o prompt que ela guardou."""
    config = load_config_or_400()
    with database.session() as session:
        if session.get(EvalRun, run_id) is None:
            raise HTTPException(status_code=404, detail="Rodada não encontrada.")

    # O que falta da rodada é o de quando a retomada começa.
    def prepare() -> Prepared:
        with database.session() as session:
            pending = pending_count(session, run_id)
            total = item_total(session, run_id)
        if pending == 0:
            raise NothingToDo("A rodada já processou todas as fotos.")
        return Prepared(
            total=total,
            done=total - pending,
            subject_id=run_id,
            work=make_work(
                database, run_id, timeout=config.model.timeout_seconds, transport=transport
            ),
        )

    jobs.submit("evaluation", prepare, subject_id=run_id)
    return _run_info(database, jobs, run_id)
