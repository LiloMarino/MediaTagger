"""Rotas do inventário, sob `/api/inventory`."""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select

from ..api import get_database, get_jobs, load_config_or_400
from ..jobs import JobBusyError, JobInfo, JobRunner
from ..state import StateDatabase
from .models import InventoryItem
from .service import (
    PHASE_INVENTORY,
    InventoryItemInfo,
    InventorySummary,
    item_info,
    make_work,
    plan_inventory,
    summarize,
)
from .thumbnails import thumbnail_path

router = APIRouter(prefix="/api/inventory", generate_unique_id_function=lambda route: route.name)

Jobs = Annotated[JobRunner, Depends(get_jobs)]
Database = Annotated[StateDatabase, Depends(get_database)]

FAILURES_LIMIT = 200


def _conflict(error: JobBusyError) -> HTTPException:
    return HTTPException(status_code=409, detail=str(error))


@router.post("/run")
def start_inventory(jobs: Jobs, database: Database) -> JobInfo:
    """Percorre a pasta de entrada e começa a registrá-la em segundo plano."""
    try:
        jobs.ensure_idle()
    except JobBusyError as error:
        raise _conflict(error) from error

    config = load_config_or_400()
    inbox = config.paths.inbox.strip()
    if not inbox:
        raise HTTPException(status_code=400, detail="Escolha a pasta de entrada na Configuração.")
    if not Path(inbox).is_dir():
        raise HTTPException(status_code=400, detail="A pasta de entrada não existe.")

    with database.session() as session:
        plan = plan_inventory(session, inbox)
    try:
        return jobs.start(
            "inventory",
            None,
            done=plan.done,
            total=plan.total,
            work=make_work(database, plan, config),
            phase=PHASE_INVENTORY,
        )
    except JobBusyError as error:
        raise _conflict(error) from error


@router.get("/summary")
def get_inventory_summary(jobs: Jobs, database: Database) -> InventorySummary:
    # O inventário que já terminou deixa a contagem final: o estado do trabalho é lido antes dela.
    job = jobs.current()
    with database.session() as session:
        return summarize(session, running=job is not None and job.kind == "inventory")


@router.get("/failures")
def list_inventory_failures(database: Database) -> list[InventoryItemInfo]:
    """As mídias presentes que não foram lidas por inteiro, com o motivo."""
    inbox = load_config_or_400().paths.inbox
    with database.session() as session:
        items = session.scalars(
            select(InventoryItem)
            .where(InventoryItem.missing.is_(False), InventoryItem.failure_reason.is_not(None))
            .order_by(InventoryItem.path)
            .limit(FAILURES_LIMIT)
        )
        return [item_info(item, inbox) for item in items]


@router.get("/items/{item_id}/thumbnail", response_class=FileResponse)
def get_inventory_thumbnail(item_id: int) -> FileResponse:
    path = thumbnail_path(item_id)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Miniatura não encontrada.")
    return FileResponse(path, media_type="image/webp")
