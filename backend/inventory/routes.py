"""Rotas do inventário, sob `/api/inventory`."""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select

from ..api import get_database, get_jobs, load_config_or_400
from ..jobs import JobInfo, JobRunner, Prepared
from ..media import MediaError
from ..mediafiles import media_kind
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
from .thumbnails import item_preview, thumbnail_path

router = APIRouter(prefix="/api/inventory", generate_unique_id_function=lambda route: route.name)

Jobs = Annotated[JobRunner, Depends(get_jobs)]
Database = Annotated[StateDatabase, Depends(get_database)]

FAILURES_LIMIT = 200


@router.post("/run")
def start_inventory(jobs: Jobs, database: Database) -> JobInfo:
    """Percorre a pasta de entrada e começa a registrá-la em segundo plano. Um inventário que já
    espera na fila é o mesmo pedido."""

    # O percurso da pasta é o de quando o inventário começa, não o de quando foi pedido.
    def prepare() -> Prepared:
        config = load_config_or_400()
        inbox = config.paths.inbox.strip()
        if not inbox:
            raise HTTPException(
                status_code=400, detail="Escolha a pasta de entrada na tela Entrada."
            )
        if not Path(inbox).is_dir():
            raise HTTPException(status_code=400, detail="A pasta de entrada não existe.")
        with database.session() as session:
            plan = plan_inventory(session, inbox)
        return Prepared(
            total=plan.total,
            done=plan.done,
            work=make_work(database, plan, config),
            phase=PHASE_INVENTORY,
        )

    return jobs.submit("inventory", prepare, dedupe_key="inventory")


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


@router.get("/items/{item_id}/preview", response_class=FileResponse)
def get_inventory_preview(item_id: int, database: Database) -> FileResponse:
    """A imagem de até 1600 px de uma mídia da entrada, para a comparação: a foto, ou o quadro do
    meio do vídeo, gerada na primeira vez e guardada. O caminho vem do registro do item, não da
    requisição, e o original só é lido."""
    with database.session() as session:
        found = session.execute(
            select(InventoryItem.path, InventoryItem.duration_seconds).where(
                InventoryItem.id == item_id, InventoryItem.missing.is_(False)
            )
        ).first()
    if found is None:
        raise HTTPException(status_code=404, detail="Não há mídia na entrada com este id.")
    path, duration_seconds = found
    try:
        target = item_preview(
            item_id, path, video=media_kind(path) == "video", duration_seconds=duration_seconds
        )
    except (OSError, MediaError) as error:
        raise HTTPException(status_code=404, detail="Não foi possível ler a mídia.") from error
    return FileResponse(target, media_type="image/webp")
