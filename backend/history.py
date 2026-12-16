"""Histórico: as execuções do diário, o relatório de cada uma e o desfazer, sob `/api/history`."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .api import get_database, get_jobs, preview_changed_response
from .inventory.duplicates import forget_kept_at, rejoin_returned
from .inventory.models import InventoryItem, KeptDuplicate
from .inventory.service import mark_present
from .jobs import JobInfo, JobRunner, Prepared, PreviewChanged
from .journal import (
    UNDO_MESSAGES,
    Journal,
    JournalOperation,
    JournalRun,
    OperationRole,
    OperationStatus,
    RunKind,
    RunNotFoundError,
    RunStatus,
    UndoAction,
    UndoError,
    UndoStep,
    make_undo_work,
    plan_undo,
    trash_emptied_at,
    undo_fingerprint,
    undoable_operations,
)
from .review.service import sync_index_at
from .state import StateDatabase

# Quantas mídias entram numa consulta só (o SQLite limita as variáveis de uma consulta).
KEPT_LOOKUP_BATCH = 500

router = APIRouter(prefix="/api/history", generate_unique_id_function=lambda route: route.name)

Jobs = Annotated[JobRunner, Depends(get_jobs)]
Database = Annotated[StateDatabase, Depends(get_database)]


def back_in_entry(database: StateDatabase, path: str) -> None:
    """A mídia que o desfazer devolveu à entrada volta a estar presente e, se continua aprovada,
    ao índice de fotos parecidas."""
    mark_present(database, path)
    sync_index_at(database, path)


class JournalRunInfo(BaseModel):
    id: int
    kind: RunKind
    status: RunStatus
    started_at: datetime
    finished_at: datetime | None
    # As operações por estado: quantas foram feitas, puladas, falharam ou seguem pendentes.
    done: int
    skipped: int
    failed: int
    pending: int
    # Uma execução de desfazer aponta para a que ela desfaz; a desfeita sabe que foi.
    undoes_run_id: int | None
    undone: bool
    # Quando a lixeira foi esvaziada levando arquivos desta execução; ela deixa de ter desfazer.
    trash_emptied_at: datetime | None
    can_undo: bool


class OperationInfo(BaseModel):
    id: int
    role: OperationRole
    source: str
    destination: str
    status: OperationStatus
    reason: str | None


class JournalRunReport(BaseModel):
    """O relatório da execução: as operações que não foram feitas, com o motivo, e, na aplicação
    da revisão, as gravações de sidecar e as mídias levadas ao destino, uma a uma."""

    run: JournalRunInfo
    issues: list[OperationInfo]
    # Cada sidecar gravado: a lista que a tela mostra para conferir o que a execução escreveu.
    written: list[OperationInfo]
    # Cada mídia que a aplicação da revisão levou ao destino.
    moved: list[OperationInfo]


class UndoStepInfo(BaseModel):
    operation_id: int
    role: OperationRole
    # Para onde o arquivo volta e onde ele está agora.
    source: str
    destination: str
    action: UndoAction
    message: str


class UndoPreview(BaseModel):
    run_id: int
    steps: list[UndoStepInfo]
    # O SHA-256 da prévia: a execução confere que ela ainda vale.
    fingerprint: str


class UndoPreviewChanged(BaseModel):
    detail: str
    preview: UndoPreview


class UndoRequest(BaseModel):
    fingerprint: str


def _keep_still_held(session: Session, operations: list[JournalOperation]) -> bool:
    """Alguma das mídias que a execução de manter decidiu manter continua mantida."""
    paths = [operation.source for operation in operations if operation.role == "keep"]
    for start in range(0, len(paths), KEPT_LOOKUP_BATCH):
        held = session.scalar(
            select(KeptDuplicate.item_id)
            .join(InventoryItem, InventoryItem.id == KeptDuplicate.item_id)
            .where(InventoryItem.path.in_(paths[start : start + KEPT_LOOKUP_BATCH]))
            .limit(1)
        )
        if held is not None:
            return True
    return False


def _run_info(session: Session, run: JournalRun) -> JournalRunInfo:
    counts = {
        status: count
        for status, count in session.execute(
            select(JournalOperation.status, func.count())
            .where(JournalOperation.run_id == run.id)
            .group_by(JournalOperation.status)
        )
    }
    undone = (
        session.scalars(
            select(JournalRun.id).where(
                JournalRun.undoes_run_id == run.id, JournalRun.status == "done"
            )
        ).first()
        is not None
    )
    emptied_at = trash_emptied_at(session, run.id)
    undoable = undoable_operations(session, run.id)
    # A execução de manter só se desfaz enquanto alguma cópia dela continua mantida.
    has_work = (
        _keep_still_held(session, undoable) if run.kind == "keep_duplicates" else bool(undoable)
    )
    can_undo = (
        run.kind not in ("undo", "restore", "empty_trash")
        and run.status != "running"
        and not undone
        and emptied_at is None
        and has_work
    )
    return JournalRunInfo(
        id=run.id,
        kind=run.kind,  # type: ignore[arg-type]
        status=run.status,  # type: ignore[arg-type]
        started_at=run.started_at,
        finished_at=run.finished_at,
        done=counts.get("done", 0),
        skipped=counts.get("skipped", 0),
        failed=counts.get("failed", 0),
        pending=counts.get("pending", 0),
        undoes_run_id=run.undoes_run_id,
        undone=undone,
        trash_emptied_at=emptied_at,
        can_undo=can_undo,
    )


def undo_step_info(step: UndoStep) -> UndoStepInfo:
    return UndoStepInfo(
        operation_id=step.operation_id,
        role=step.role,
        source=step.source,
        destination=step.destination,
        action=step.action,
        message=UNDO_MESSAGES[step.action],
    )


def _undo_preview(run_id: int, steps: list[UndoStep]) -> UndoPreview:
    return UndoPreview(
        run_id=run_id,
        steps=[undo_step_info(step) for step in steps],
        fingerprint=undo_fingerprint(run_id, steps),
    )


def _plan_or_error(database: StateDatabase, run_id: int) -> list[UndoStep]:
    try:
        with database.session() as session:
            return plan_undo(session, run_id)
    except RunNotFoundError as error:
        raise HTTPException(status_code=404, detail="Execução não encontrada.") from error
    except UndoError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


def _operation_info(operation: JournalOperation) -> OperationInfo:
    return OperationInfo(
        id=operation.id,
        role=operation.role,  # type: ignore[arg-type]
        source=operation.source,
        destination=operation.destination,
        status=operation.status,  # type: ignore[arg-type]
        reason=operation.reason,
    )


@router.get("/runs")
def list_runs(database: Database) -> list[JournalRunInfo]:
    """As execuções do diário, da mais nova para a mais antiga."""
    with database.session() as session:
        runs = session.scalars(select(JournalRun).order_by(JournalRun.id.desc()))
        return [_run_info(session, run) for run in runs]


@router.get("/runs/{run_id}/report")
def get_run_report(run_id: int, database: Database) -> JournalRunReport:
    with database.session() as session:
        run = session.get(JournalRun, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Execução não encontrada.")
        operations = session.scalars(
            select(JournalOperation)
            .where(JournalOperation.run_id == run_id)
            .order_by(JournalOperation.id)
        ).all()
        infos = [_operation_info(operation) for operation in operations]
        return JournalRunReport(
            run=_run_info(session, run),
            issues=[info for info in infos if info.status in ("skipped", "failed", "pending")],
            written=[
                info for info in infos if info.role == "sidecar_write" and info.status == "done"
            ],
            moved=[
                info
                for info in infos
                if run.kind == "apply" and info.role == "media" and info.status == "done"
            ],
        )


@router.post("/runs/{run_id}/undo/preview")
def preview_undo(run_id: int, database: Database) -> UndoPreview:
    """O que desfazer a execução faria agora, arquivo a arquivo."""
    return _undo_preview(run_id, _plan_or_error(database, run_id))


@router.post(
    "/runs/{run_id}/undo", response_model=JobInfo, responses={409: {"model": UndoPreviewChanged}}
)
def undo_run(
    run_id: int, request: UndoRequest, jobs: Jobs, database: Database
) -> JobInfo | JSONResponse:
    """Confere que a prévia do desfazer ainda vale e desfaz a execução em segundo plano."""

    # A prévia é conferida quando o desfazer começa, e a execução entra no diário só depois da
    # conferência.
    def prepare() -> Prepared:
        steps = _plan_or_error(database, run_id)
        preview = _undo_preview(run_id, steps)
        if preview.fingerprint != request.fingerprint:
            raise PreviewChanged(
                UndoPreviewChanged(
                    detail=(
                        "O estado dos arquivos mudou desde a prévia. "
                        "Confira a nova antes de desfazer."
                    ),
                    preview=preview,
                )
            )
        undo_run_id = Journal(database).begin_run("undo", undoes_run_id=run_id)
        return Prepared(
            total=len(steps),
            subject_id=undo_run_id,
            work=make_undo_work(
                database,
                undo_run_id,
                steps,
                lambda path: back_in_entry(database, path),
                lambda path: forget_kept_at(database, path),
                lambda paths: rejoin_returned(database, paths),
            ),
        )

    try:
        return jobs.submit("undo", prepare)
    except PreviewChanged as changed:
        return preview_changed_response(changed)
