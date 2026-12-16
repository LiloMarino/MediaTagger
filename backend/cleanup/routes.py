"""Rotas da Limpeza, sob `/api/cleanup`: o resumo, os dias com as fotos, a decisão de cada foto, a
pré-marcação de novo, os sinais que faltam e descartar as marcadas (D7: prévia e execução)."""

import mimetypes
import os
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from sqlalchemy import select

from ..api import get_database, get_jobs, load_config_or_400, preview_changed_response
from ..inventory.cleanup import candidate_photos, remark
from ..inventory.models import InventoryItem
from ..inventory.thumbnails import item_preview
from ..jobs import JobInfo, JobRunner, NothingToDo, Prepared, PreviewChanged
from ..journal import Journal
from ..media import MediaError
from ..state import StateDatabase
from .service import (
    PHASE_SIGNALS,
    CleanupDaysPage,
    CleanupDecision,
    CleanupPreview,
    CleanupPreviewChanged,
    CleanupStateFilter,
    CleanupSummary,
    CleanupTabDecision,
    build_preview,
    list_days,
    list_tab_decisions,
    make_discard_work,
    make_signals_work,
    pending_signal_ids,
    set_decision,
    summarize,
)

router = APIRouter(prefix="/api/cleanup", generate_unique_id_function=lambda route: route.name)

Jobs = Annotated[JobRunner, Depends(get_jobs)]
Database = Annotated[StateDatabase, Depends(get_database)]

DAYS_PAGE_LIMIT = 10


class SetDecisionRequest(BaseModel):
    item_ids: list[int]
    # Vazio devolve a foto a "sem decisão": vale a sugestão do app.
    decision: CleanupDecision | None


class DiscardRequest(BaseModel):
    # A impressão digital da prévia que a pessoa viu.
    fingerprint: str


def _preview_or_400(database: StateDatabase) -> CleanupPreview:
    config = load_config_or_400()
    if not config.paths.inbox.strip():
        raise HTTPException(status_code=400, detail="Escolha a pasta de entrada na tela Entrada.")
    with database.session() as session:
        return build_preview(session, config)


@router.get("/summary")
def get_cleanup_summary(database: Database) -> CleanupSummary:
    with database.session() as session:
        return summarize(session)


@router.get("/days")
def get_cleanup_days(
    database: Database,
    offset: int = 0,
    limit: int = DAYS_PAGE_LIMIT,
    state: CleanupStateFilter = "all",
    after: date | None = None,
) -> CleanupDaysPage:
    """Os dias da entrada, uma página por vez, cada um com as fotos dele; `state` deixa só as
    fotos de um dos quatro estados e `after` começa a página depois daquele dia."""
    config = load_config_or_400()
    with database.session() as session:
        return list_days(
            session,
            config.paths.inbox,
            max(offset, 0),
            min(max(limit, 1), DAYS_PAGE_LIMIT),
            state,
            after,
        )


@router.get("/decisions")
def get_cleanup_decisions(
    database: Database, state: CleanupStateFilter = "all"
) -> list[CleanupTabDecision]:
    """Todas as fotos da aba `state`, cada uma com a decisão de agora."""
    with database.session() as session:
        return list_tab_decisions(session, state)


@router.post("/decisions", status_code=204)
def post_cleanup_decision(request: SetDecisionRequest, database: Database) -> None:
    """Grava a decisão das fotos escolhidas: descartar, manter ou nenhuma."""
    if not request.item_ids:
        raise HTTPException(status_code=400, detail="Escolha ao menos uma foto.")
    set_decision(database, request.item_ids, request.decision)


@router.post("/remark", status_code=204)
def remark_cleanup(database: Database) -> None:
    """Refaz só a pré-marcação, com os limites de agora (nitidez e lado maior) e os sinais já
    guardados."""
    config = load_config_or_400()
    remark(database, config.paths.inbox, config.cleanup.blur_limit, config.cleanup.min_side)


@router.post("/signals", response_model=JobInfo)
def calculate_cleanup_signals(jobs: Jobs, database: Database) -> JobInfo:
    """Calcula os sinais das fotos já inventariadas que ainda não os têm, em segundo plano. Um
    pedido que ainda espera na fila é o mesmo."""

    # O que falta é o que há quando a tarefa começa, não quando foi pedida.
    def prepare() -> Prepared:
        config = load_config_or_400()
        with database.session() as session:
            item_ids = pending_signal_ids(session)
        if not item_ids:
            raise NothingToDo("Os sinais de todas as fotos já estão calculados.")
        return Prepared(
            total=len(item_ids),
            work=make_signals_work(database, config, item_ids),
            phase=PHASE_SIGNALS,
        )

    return jobs.submit("cleanup_signals", prepare, dedupe_key="cleanup_signals")


@router.post("/preview")
def preview_discard(database: Database) -> CleanupPreview:
    """O que descartar levaria agora para a lixeira: cada foto marcada e o espaço que ocupa."""
    return _preview_or_400(database)


@router.post("/discard", response_model=JobInfo, responses={409: {"model": CleanupPreviewChanged}})
def discard_marked(
    request: DiscardRequest, jobs: Jobs, database: Database
) -> JobInfo | JSONResponse:
    """Confere que a prévia ainda vale e leva, em segundo plano, as fotos marcadas para a lixeira.
    O mesmo pedido que ainda espera na fila é a mesma tarefa."""

    # A prévia é conferida quando a mudança começa, e a execução entra no diário só depois da
    # conferência.
    def prepare() -> Prepared:
        preview = _preview_or_400(database)
        if preview.fingerprint != request.fingerprint:
            raise PreviewChanged(
                CleanupPreviewChanged(
                    detail=(
                        "A prévia mudou desde que você a abriu. Confira a nova antes de continuar."
                    ),
                    preview=preview,
                )
            )
        if not preview.items:
            raise HTTPException(status_code=400, detail="Não há foto marcada para descartar.")
        run_id = Journal(database).begin_run("cleanup")
        return Prepared(
            total=len(preview.items),
            subject_id=run_id,
            work=make_discard_work(database, run_id, preview.items),
        )

    try:
        return jobs.submit("cleanup", prepare, dedupe_key=request.fingerprint)
    except PreviewChanged as changed:
        return preview_changed_response(changed)


@router.get("/items/{item_id}/zoom", response_class=FileResponse)
def get_cleanup_zoom(item_id: int, database: Database) -> FileResponse:
    """A imagem da lupa, de até 1600 px: a foto, ou o quadro do meio do vídeo, gerada na primeira
    vez e guardada. O caminho vem do registro da mídia, não da requisição."""
    with database.session() as session:
        found = session.execute(
            select(InventoryItem.path, InventoryItem.kind, InventoryItem.duration_seconds).where(
                *candidate_photos(), InventoryItem.id == item_id
            )
        ).first()
    if found is None:
        raise HTTPException(status_code=404, detail="A Limpeza não tem mídia com este id.")
    path, kind, duration_seconds = found
    try:
        target = item_preview(
            item_id, path, video=kind == "video", duration_seconds=duration_seconds
        )
    except (OSError, MediaError) as error:
        raise HTTPException(status_code=404, detail="Não foi possível ler a mídia.") from error
    return FileResponse(target, media_type="image/webp")


@router.get("/items/{item_id}/video", response_class=FileResponse)
def get_cleanup_video(item_id: int, database: Database) -> FileResponse:
    """O arquivo do vídeo, para o player tocar: só lido, aos trechos que o player pede (Range). O
    caminho vem do registro da mídia, não da requisição."""
    with database.session() as session:
        path = session.scalar(
            select(InventoryItem.path).where(
                *candidate_photos(), InventoryItem.id == item_id, InventoryItem.kind == "video"
            )
        )
    if path is None or not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="A Limpeza não tem vídeo com este id.")
    media_type = mimetypes.guess_type(path)[0] or "application/octet-stream"
    return FileResponse(path, media_type=media_type)
