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
from ..jobs import JobBusyError, JobRunner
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


def _conflict(error: JobBusyError) -> HTTPException:
    return HTTPException(status_code=409, detail=str(error))


def _run_info(database: StateDatabase, run_id: int) -> RunInfo:
    with database.session() as session:
        run = session.get(EvalRun, run_id)
        assert run is not None
        return summarize(session, run).run


@router.post("/runs")
def start_evaluation_run(
    body: StartRunRequest, jobs: Jobs, database: Database, transport: Transport
) -> RunInfo:
    """Sorteia a amostra de agora, guarda a rodada e começa a rodá-la em segundo plano."""
    try:
        jobs.ensure_idle()
    except JobBusyError as error:
        raise _conflict(error) from error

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

    try:
        jobs.start(
            "evaluation",
            run_id,
            done=0,
            total=total,
            work=make_work(
                database, run_id, timeout=config.model.timeout_seconds, transport=transport
            ),
        )
    except JobBusyError as error:
        raise _conflict(error) from error
    return _run_info(database, run_id)


@router.get("/runs")
def list_evaluation_runs(database: Database) -> list[RunInfo]:
    with database.session() as session:
        runs = session.scalars(select(EvalRun).order_by(EvalRun.id.desc()))
        return [summarize(session, run).run for run in runs]


@router.get("/runs/{run_id}")
def get_evaluation_report(run_id: int, database: Database) -> RunReport:
    """O relatório calculado das linhas de agora: uma rodada em andamento mostra o parcial."""
    try:
        inbox_photos = count_inbox_photos(config_store.load_config().paths.inbox)
    except ConfigError:
        inbox_photos = None
    with database.session() as session:
        run = session.get(EvalRun, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Rodada não encontrada.")
        return summarize(session, run, inbox_photos=inbox_photos)


@router.post("/runs/{run_id}/resume")
def resume_evaluation_run(
    run_id: int, jobs: Jobs, database: Database, transport: Transport
) -> RunInfo:
    """Continua a rodada só com o que falta, com o modelo e o prompt que ela guardou."""
    try:
        jobs.ensure_idle()
    except JobBusyError as error:
        raise _conflict(error) from error

    config = load_config_or_400()
    with database.session() as session:
        run = session.get(EvalRun, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Rodada não encontrada.")
        pending = pending_count(session, run_id)
        if pending == 0:
            raise HTTPException(status_code=409, detail="A rodada já processou todas as fotos.")
        total = item_total(session, run_id)

    try:
        jobs.start(
            "evaluation",
            run_id,
            done=total - pending,
            total=total,
            work=make_work(
                database, run_id, timeout=config.model.timeout_seconds, transport=transport
            ),
        )
    except JobBusyError as error:
        raise _conflict(error) from error
    return _run_info(database, run_id)
