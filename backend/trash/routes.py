"""Rotas da lixeira, sob `/api/trash` (D7: prévia e execução)."""

import mimetypes
import os
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from ..api import get_database, get_jobs, preview_changed_response
from ..history import UndoStepInfo, undo_step_info
from ..inventory.duplicates import rejoin_returned
from ..inventory.service import mark_present
from ..inventory.thumbnails import original_thumbnail, trash_preview, trash_video_thumbnail
from ..jobs import JobInfo, JobRunner, Prepared, PreviewChanged
from ..journal import Journal, UndoStep, make_undo_work
from ..media import MediaError
from ..mediafiles import media_kind
from ..review.service import revert_rejected_at, sync_index_at
from ..state import StateDatabase
from .service import (
    EmptyPreview,
    RestoreError,
    TrashContents,
    TrashedMedia,
    describe_trash,
    list_trash,
    make_empty_work,
    plan_empty,
    plan_restore,
    restore_fingerprint,
    video_durations,
)

router = APIRouter(prefix="/api/trash", generate_unique_id_function=lambda route: route.name)

Jobs = Annotated[JobRunner, Depends(get_jobs)]
Database = Annotated[StateDatabase, Depends(get_database)]


class RestoreItems(BaseModel):
    # As mídias da lixeira a restaurar: o id da operação que as levou para lá.
    operation_ids: list[int]


class RestoreRequest(RestoreItems):
    # A impressão digital da prévia que a pessoa viu.
    fingerprint: str


class EmptyRequest(BaseModel):
    fingerprint: str


class EmptyPreviewChanged(BaseModel):
    detail: str
    preview: EmptyPreview


class RestorePreview(BaseModel):
    # Cada arquivo, para onde volta e o que o disco de agora pede.
    steps: list[UndoStepInfo]
    # O SHA-256 da prévia: a execução confere que ela ainda vale.
    fingerprint: str


class RestorePreviewChanged(BaseModel):
    detail: str
    preview: RestorePreview


def _plan_or_400(database: StateDatabase, operation_ids: list[int]) -> list[UndoStep]:
    try:
        with database.session() as session:
            return plan_restore(session, operation_ids)
    except RestoreError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


def _restore_preview(steps: list[UndoStep]) -> RestorePreview:
    return RestorePreview(
        steps=[undo_step_info(step) for step in steps], fingerprint=restore_fingerprint(steps)
    )


@router.get("/items")
def get_trash(database: Database) -> TrashContents:
    """O que está na lixeira, agrupado pela execução que mandou."""
    with database.session() as session:
        return describe_trash(session, list_trash(session))


def _trashed_or_404(
    database: StateDatabase, operation_id: int
) -> tuple[TrashedMedia, float | None]:
    """A mídia da lixeira de `operation_id` e a duração dela, se for vídeo. O caminho vem do diário,
    não da requisição."""
    with database.session() as session:
        entry = next(
            (item for item in list_trash(session) if item.media.operation_id == operation_id),
            None,
        )
        if entry is None:
            raise HTTPException(status_code=404, detail="A mídia não está na lixeira.")
        return entry, video_durations(session, [entry]).get(operation_id)


@router.get("/items/{operation_id}/thumbnail", response_class=FileResponse)
def get_trash_thumbnail(operation_id: int, database: Database) -> FileResponse:
    """A miniatura de uma mídia da lixeira: a foto, ou o quadro do meio do vídeo."""
    entry, duration = _trashed_or_404(database, operation_id)
    path = os.path.normpath(entry.media.path)
    try:
        if media_kind(path) == "video":
            target = trash_video_thumbnail(path, duration)
        else:
            target = original_thumbnail(path)
    except (OSError, MediaError) as error:
        raise HTTPException(status_code=404, detail="Não foi possível ler a mídia.") from error
    return FileResponse(target, media_type="image/webp")


@router.get("/items/{operation_id}/zoom", response_class=FileResponse)
def get_trash_zoom(operation_id: int, database: Database) -> FileResponse:
    """A imagem ampliada de uma mídia da lixeira, de até 1600 px: a foto, ou o quadro do meio do
    vídeo, que serve de capa do player."""
    entry, duration = _trashed_or_404(database, operation_id)
    path = os.path.normpath(entry.media.path)
    try:
        target = trash_preview(path, video=media_kind(path) == "video", duration_seconds=duration)
    except (OSError, MediaError) as error:
        raise HTTPException(status_code=404, detail="Não foi possível ler a mídia.") from error
    return FileResponse(target, media_type="image/webp")


@router.get("/items/{operation_id}/video", response_class=FileResponse)
def get_trash_video(operation_id: int, database: Database) -> FileResponse:
    """O arquivo do vídeo da lixeira, para o player tocar: só lido, aos trechos que o player pede
    (Range)."""
    entry, _ = _trashed_or_404(database, operation_id)
    path = os.path.normpath(entry.media.path)
    if media_kind(path) != "video":
        raise HTTPException(status_code=404, detail="A mídia não é um vídeo.")
    media_type = mimetypes.guess_type(path)[0] or "application/octet-stream"
    return FileResponse(path, media_type=media_type)


def back_to_flow(database: StateDatabase, path: str) -> None:
    """A mídia restaurada pela Lixeira volta ao fluxo: presente no inventário, a revisar se tinha
    sido rejeitada e, se continua aprovada, de volta ao índice de fotos parecidas."""
    mark_present(database, path)
    revert_rejected_at(database, path)
    sync_index_at(database, path)


@router.post("/restore/preview")
def preview_restore(body: RestoreItems, database: Database) -> RestorePreview:
    """O que restaurar as mídias faria agora, arquivo a arquivo."""
    return _restore_preview(_plan_or_400(database, body.operation_ids))


@router.post("/restore", response_model=JobInfo, responses={409: {"model": RestorePreviewChanged}})
def restore(request: RestoreRequest, jobs: Jobs, database: Database) -> JobInfo | JSONResponse:
    """Confere que a prévia ainda vale e restaura as mídias em segundo plano."""

    # A prévia é conferida quando a restauração começa, e a execução entra no diário só depois da
    # conferência.
    def prepare() -> Prepared:
        steps = _plan_or_400(database, request.operation_ids)
        preview = _restore_preview(steps)
        if preview.fingerprint != request.fingerprint:
            raise PreviewChanged(
                RestorePreviewChanged(
                    detail=(
                        "O estado dos arquivos mudou desde a prévia. "
                        "Confira a nova antes de restaurar."
                    ),
                    preview=preview,
                )
            )
        run_id = Journal(database).begin_run("restore")
        return Prepared(
            total=len(steps),
            subject_id=run_id,
            work=make_undo_work(
                database,
                run_id,
                steps,
                lambda path: back_to_flow(database, path),
                on_finished=lambda paths: rejoin_returned(database, paths),
            ),
        )

    try:
        return jobs.submit("restore", prepare)
    except PreviewChanged as changed:
        return preview_changed_response(changed)


@router.post("/empty/preview")
def preview_empty(database: Database) -> EmptyPreview:
    """Quantos arquivos e quanto espaço o esvaziamento libera."""
    with database.session() as session:
        return plan_empty(list_trash(session))[0]


@router.post("/empty", response_model=JobInfo, responses={409: {"model": EmptyPreviewChanged}})
def empty_trash(request: EmptyRequest, jobs: Jobs, database: Database) -> JobInfo | JSONResponse:
    """Confere que a prévia ainda vale e apaga de vez o que está na lixeira, em segundo plano."""

    # A prévia é conferida quando o esvaziamento começa, e a execução entra no diário só depois da
    # conferência.
    def prepare() -> Prepared:
        with database.session() as session:
            preview, files = plan_empty(list_trash(session))
        if preview.fingerprint != request.fingerprint:
            raise PreviewChanged(
                EmptyPreviewChanged(
                    detail="A lixeira mudou desde a prévia. Confira a nova antes de esvaziar.",
                    preview=preview,
                )
            )
        if not files:
            raise HTTPException(status_code=400, detail="A lixeira está vazia.")
        run_id = Journal(database).begin_run("empty_trash")
        return Prepared(
            total=len(files),
            subject_id=run_id,
            work=make_empty_work(database, run_id, files),
        )

    try:
        return jobs.submit("empty_trash", prepare)
    except PreviewChanged as changed:
        return preview_changed_response(changed)
