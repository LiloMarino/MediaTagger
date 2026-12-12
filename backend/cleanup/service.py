"""A Limpeza: as fotos e os vídeos da entrada por dia com a pré-marcação e a decisão de cada um, a
prévia e a execução de descartar os marcados (eles vão para a lixeira) e o cálculo dos sinais que
faltam."""

import hashlib
import json
import os
from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Literal, cast

from pydantic import BaseModel
from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.orm import Session

from ..config import AppConfig
from ..inventory.cleanup import (
    DISCARD,
    KEEP,
    candidate_photos,
    marked_for_cleanup,
    remark,
)
from ..inventory.models import InventoryItem
from ..inventory.photo import read_camera_data
from ..inventory.service import mark_moved
from ..inventory.signals import CleanupReason, sharpness_of
from ..inventory.thumbnails import thumbnail_path
from ..jobs import JobContext, Work
from ..journal import SIDECAR_SUFFIX, Journal
from ..mediafiles import MediaKind, relative_to_inbox
from ..state import StateDatabase
from ..trash.service import send_to_trash

PHASE_SIGNALS = "Sinais da Limpeza"

CleanupDecision = Literal["discard", "keep"]


class CleanupPhoto(BaseModel):
    item_id: int
    # O caminho a partir da pasta de entrada.
    relative_path: str
    kind: MediaKind
    # A duração do vídeo; vazia na foto.
    duration_seconds: float | None
    size: int
    width: int | None
    height: int | None
    taken_at: datetime
    # A nitidez da miniatura (variância do laplaciano); vazia até o cálculo dos sinais.
    sharpness: float | None
    # Por que o app sugere descartar; vazio quando não sugere.
    reason: CleanupReason | None
    # A decisão de quem usa; vazia vale a sugestão.
    decision: CleanupDecision | None
    # A foto sai ao descartar: foi decidida para sair, ou não foi decidida e o app a sugere.
    marked: bool


class CleanupDay(BaseModel):
    day: date
    photos: list[CleanupPhoto]


class CleanupDaysPage(BaseModel):
    # Quantos dias e quantas fotos há, em todas as páginas.
    total_days: int
    total_photos: int
    days: list[CleanupDay]


class CleanupSummary(BaseModel):
    # As fotos da entrada que a Limpeza mostra.
    photos: int
    # As que saem ao descartar, e as que quem usa decidiu manter.
    marked: int
    kept: int
    # As fotos cujos sinais (nitidez e EXIF) ainda não foram calculados.
    missing_signals: int


class CleanupItem(BaseModel):
    item_id: int
    # O caminho completo e o relativo à entrada (que se repete dentro da lixeira).
    path: str
    relative_path: str
    size: int
    has_sidecar: bool
    reason: CleanupReason | None
    decision: CleanupDecision | None


class CleanupPreview(BaseModel):
    items: list[CleanupItem]
    size_bytes: int
    # O SHA-256 do conteúdo da prévia: o servidor confere que o que vai para a lixeira é o que a
    # pessoa viu.
    fingerprint: str


class CleanupPreviewChanged(BaseModel):
    """A resposta 409 da execução quando a prévia mudou: a nova vem junto."""

    detail: str
    preview: CleanupPreview


def _is_marked(decision: str | None, reason: str | None) -> bool:
    return decision == DISCARD or (decision is None and reason is not None)


def _count(session: Session, *conditions: ColumnElement[bool]) -> int:
    return session.scalar(select(func.count()).select_from(InventoryItem).where(*conditions)) or 0


def _missing_signals_condition() -> list[ColumnElement[bool]]:
    return [
        InventoryItem.kind == "photo",
        InventoryItem.missing.is_(False),
        InventoryItem.failure_reason.is_(None),
        InventoryItem.has_thumbnail.is_(True),
        InventoryItem.sharpness.is_(None),
    ]


def summarize(session: Session) -> CleanupSummary:
    candidates = candidate_photos()
    return CleanupSummary(
        photos=_count(session, *candidates),
        marked=_count(session, *candidates, marked_for_cleanup()),
        kept=_count(session, *candidates, InventoryItem.cleanup_decision == KEEP),
        missing_signals=_count(session, *_missing_signals_condition()),
    )


def list_days(session: Session, inbox: str, offset: int, limit: int) -> CleanupDaysPage:
    """Os dias da entrada em ordem, `limit` por vez a partir de `offset`, cada um com as fotos na
    ordem da hora. O dia é o da data de captura da foto."""
    candidates = candidate_photos()
    day = func.date(InventoryItem.taken_at)
    total_days = session.scalar(select(func.count(func.distinct(day))).where(*candidates)) or 0
    page = session.scalars(
        select(day).where(*candidates).group_by(day).order_by(day).offset(offset).limit(limit)
    ).all()
    items = session.scalars(
        select(InventoryItem)
        .where(*candidates, day.in_(page))
        .order_by(InventoryItem.taken_at, InventoryItem.path)
    ).all()
    by_day: dict[str, list[CleanupPhoto]] = {name: [] for name in page}
    for item in items:
        taken_at = cast(datetime, item.taken_at)
        by_day[taken_at.date().isoformat()].append(
            CleanupPhoto(
                item_id=item.id,
                relative_path=relative_to_inbox(item.path, inbox),
                kind=cast(MediaKind, item.kind),
                duration_seconds=item.duration_seconds,
                size=item.size,
                width=item.width,
                height=item.height,
                taken_at=taken_at,
                sharpness=item.sharpness,
                reason=cast(CleanupReason | None, item.cleanup_reason),
                decision=cast(CleanupDecision | None, item.cleanup_decision),
                marked=_is_marked(item.cleanup_decision, item.cleanup_reason),
            )
        )
    return CleanupDaysPage(
        total_days=total_days,
        total_photos=_count(session, *candidates),
        days=[CleanupDay(day=date.fromisoformat(name), photos=by_day[name]) for name in page],
    )


def set_decision(
    database: StateDatabase, item_ids: Sequence[int], decision: CleanupDecision | None
) -> int:
    """Grava a decisão das fotos da Limpeza (vazia volta a valer a sugestão); devolve quantas
    fotos a Limpeza mostra entre as pedidas."""
    with database.session() as session:
        shown = list(
            session.scalars(
                select(InventoryItem.id).where(*candidate_photos(), InventoryItem.id.in_(item_ids))
            )
        )
        session.execute(
            update(InventoryItem)
            .where(InventoryItem.id.in_(shown))
            .values(cleanup_decision=decision)
        )
        session.commit()
    return len(shown)


def _fingerprint(items: Sequence[CleanupItem]) -> str:
    content = [item.model_dump(mode="json") for item in items]
    return hashlib.sha256(
        json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def build_preview(session: Session, config: AppConfig) -> CleanupPreview:
    """Cada foto marcada que a Limpeza mostra, na ordem do caminho."""
    inbox = config.paths.inbox
    rows = session.scalars(
        select(InventoryItem)
        .where(*candidate_photos(), marked_for_cleanup())
        .order_by(InventoryItem.path)
    )
    items = [
        CleanupItem(
            item_id=item.id,
            path=item.path,
            relative_path=relative_to_inbox(item.path, inbox),
            size=item.size,
            has_sidecar=os.path.isfile(item.path + SIDECAR_SUFFIX),
            reason=cast(CleanupReason | None, item.cleanup_reason),
            decision=cast(CleanupDecision | None, item.cleanup_decision),
        )
        for item in rows
    ]
    return CleanupPreview(
        items=items, size_bytes=sum(item.size for item in items), fingerprint=_fingerprint(items)
    )


def mark_discarded(database: StateDatabase, item_id: int) -> None:
    """A foto que foi para a lixeira sai da entrada e perde a decisão: ao voltar, ela volta sem
    decisão e com a pré-marcação que os sinais dão."""
    mark_moved(database, item_id)
    with database.session() as session:
        session.execute(
            update(InventoryItem).where(InventoryItem.id == item_id).values(cleanup_decision=None)
        )
        session.commit()


def make_discard_work(
    database: StateDatabase, run_id: int, selected: Sequence[CleanupItem]
) -> Work:
    """O trabalho da execução: leva cada foto marcada, com o sidecar, para a lixeira pelo diário.
    A parada vale depois do arquivo em curso."""
    journal = Journal(database)

    def work(context: JobContext) -> None:
        done = 0
        try:
            for item in selected:
                if context.stop_requested:
                    journal.finish_run(run_id, "stopped")
                    return
                result = send_to_trash(journal, run_id, item.path, item.relative_path)
                if result.status == "done":
                    mark_discarded(database, item.item_id)
                done += 1
                context.advance(done)
            journal.finish_run(run_id, "done")
        except Exception:
            journal.finish_run(run_id, "failed")
            raise

    return work


def pending_signal_ids(session: Session) -> list[int]:
    return list(
        session.scalars(
            select(InventoryItem.id)
            .where(*_missing_signals_condition())
            .order_by(InventoryItem.path)
        )
    )


def make_signals_work(database: StateDatabase, config: AppConfig, item_ids: Sequence[int]) -> Work:
    """Calcula os sinais das fotos já inventariadas: a nitidez sai da miniatura guardada e o EXIF
    do original, só lido. Cada resultado vai para o estado assim que sai, e a pré-marcação se
    refaz ao fim, também numa parada."""

    def work(context: JobContext) -> None:
        context.begin_phase(PHASE_SIGNALS, done=0, total=len(item_ids))
        try:
            for done, item_id in enumerate(item_ids, start=1):
                if context.stop_requested:
                    return
                _calculate_signals(database, item_id)
                context.advance(done)
        finally:
            remark(database, config.paths.inbox, config.cleanup.blur_limit)

    return work


def _calculate_signals(database: StateDatabase, item_id: int) -> None:
    with database.session() as session:
        item = session.get(InventoryItem, item_id)
        if item is None:
            return
        thumbnail = thumbnail_path(item_id)
        if not thumbnail.is_file():
            return
        try:
            item.sharpness = sharpness_of(thumbnail)
        except (OSError, ValueError):
            return
        item.has_camera_data = read_camera_data(Path(item.path))
        session.commit()
