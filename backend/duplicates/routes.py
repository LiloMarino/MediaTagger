"""Rotas de tirar duplicatas para a lixeira, sob `/api/duplicates` (D7: prévia e execução)."""

import os
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from sqlalchemy import select

from ..api import get_database, get_jobs, load_config_or_400, preview_changed_response
from ..inventory.models import DuplicateMark
from ..inventory.thumbnails import original_thumbnail
from ..jobs import JobInfo, JobRunner, Prepared, PreviewChanged
from ..journal import Journal
from ..media import MediaError
from ..mediafiles import media_kind
from ..state import StateDatabase
from .service import (
    DuplicateMovePreview,
    DuplicatesPreviewChanged,
    build_preview,
    make_move_work,
)

router = APIRouter(prefix="/api/duplicates", generate_unique_id_function=lambda route: route.name)

Jobs = Annotated[JobRunner, Depends(get_jobs)]
Database = Annotated[StateDatabase, Depends(get_database)]


class MoveDuplicatesRequest(BaseModel):
    # A impressão digital da prévia que a pessoa viu e os itens que ela deixou marcados.
    fingerprint: str
    item_ids: list[int]


def _preview_or_400(database: StateDatabase) -> DuplicateMovePreview:
    config = load_config_or_400()
    if not config.paths.inbox.strip():
        raise HTTPException(status_code=400, detail="Escolha a pasta de entrada na tela Entrada.")
    with database.session() as session:
        return build_preview(session, config)


@router.post("/preview")
def preview_move_duplicates(database: Database) -> DuplicateMovePreview:
    """O que a execução tiraria agora: cada duplicata marcada e o original dela."""
    return _preview_or_400(database)


@router.post("/move", response_model=JobInfo, responses={409: {"model": DuplicatesPreviewChanged}})
def move_duplicates(
    request: MoveDuplicatesRequest, jobs: Jobs, database: Database
) -> JobInfo | JSONResponse:
    """Confere que a prévia ainda vale e leva, em segundo plano, as duplicatas marcadas na tela
    para a lixeira. O mesmo pedido que ainda espera na fila é a mesma tarefa."""

    # A prévia é conferida quando a mudança começa, e a execução entra no diário só depois da
    # conferência.
    def prepare() -> Prepared:
        preview = _preview_or_400(database)
        if preview.fingerprint != request.fingerprint:
            raise PreviewChanged(
                DuplicatesPreviewChanged(
                    detail=(
                        "A prévia mudou desde que você a abriu. Confira a nova antes de continuar."
                    ),
                    preview=preview,
                )
            )

        chosen = set(request.item_ids)
        selected = [item for item in preview.items if item.item_id in chosen]
        if len(selected) != len(chosen):
            raise HTTPException(status_code=400, detail="Há itens que não estão na prévia.")
        if not selected:
            raise HTTPException(status_code=400, detail="Marque ao menos uma duplicata para mover.")
        kept_ids = [item.item_id for item in preview.items if item.item_id not in chosen]

        run_id = Journal(database).begin_run("move_duplicates")
        return Prepared(
            total=len(selected),
            subject_id=run_id,
            work=make_move_work(database, run_id, selected, kept_ids),
        )

    request_key = f"{request.fingerprint}:{','.join(map(str, sorted(set(request.item_ids))))}"
    try:
        return jobs.submit("move_duplicates", prepare, dedupe_key=request_key)
    except PreviewChanged as changed:
        return preview_changed_response(changed)


@router.get("/items/{item_id}/original-thumbnail", response_class=FileResponse)
def get_original_thumbnail(item_id: int, database: Database) -> FileResponse:
    """A miniatura do original de uma marca existente: o caminho vem da marca, não da requisição."""
    with database.session() as session:
        original = session.scalars(
            select(DuplicateMark.original_path).where(DuplicateMark.item_id == item_id)
        ).first()
    if original is None:
        raise HTTPException(status_code=404, detail="Não há marca de duplicata para este item.")
    if media_kind(original) != "photo":
        raise HTTPException(status_code=404, detail="O original não é uma foto.")
    try:
        path = original_thumbnail(os.path.normpath(original))
    except (OSError, MediaError) as error:
        raise HTTPException(status_code=404, detail="Não foi possível ler o original.") from error
    return FileResponse(path, media_type="image/webp")
