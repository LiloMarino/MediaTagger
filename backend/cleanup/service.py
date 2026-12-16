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
    CleanupState,
    candidate_photos,
    cleanup_state,
    marked_for_cleanup,
    remark,
)
from ..inventory.models import CleanupRound, InventoryItem
from ..inventory.photo import read_camera_data
from ..inventory.service import mark_moved
from ..inventory.signals import CleanupReason, sharpness_of
from ..inventory.thumbnails import thumbnail_path
from ..jobs import JobContext, Work
from ..journal import SIDECAR_SUFFIX, Journal
from ..mediafiles import MediaKind, relative_to_inbox
from ..state import SQL_IN_BATCH, StateDatabase
from ..trash.service import send_to_trash

PHASE_SIGNALS = "Sinais da Limpeza"

CleanupDecision = Literal["discard", "keep"]

# A aba da grade: um dos quatro estados, ou todos.
CleanupStateFilter = Literal["all", "none", "auto", "discarded", "kept"]


class CleanupTabDecision(BaseModel):
    item_id: int
    # A decisão de quem usa; vazia vale a sugestão.
    decision: CleanupDecision | None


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
    # Sem decisão, descartada automaticamente (motivo e sem decisão), descartada por quem usa ou
    # mantida. Descartada e automática saem ao descartar.
    state: CleanupState


class CleanupDay(BaseModel):
    day: date
    photos: list[CleanupPhoto]


class CleanupDaysPage(BaseModel):
    # Quantos dias e quantas fotos há do estado pedido, em todas as páginas.
    total_days: int
    total_photos: int
    days: list[CleanupDay]


class CleanupReasonCount(BaseModel):
    reason: CleanupReason
    count: int


class CleanupSummary(BaseModel):
    # As fotos da entrada que a Limpeza mostra, e quantas há em cada um dos quatro estados.
    photos: int
    none: int
    auto: int
    discarded: int
    kept: int
    # As que saem ao descartar: as descartadas por quem usa e as automáticas.
    marked: int
    # As automáticas por motivo, da mais numerosa à menos; só os motivos que têm foto.
    auto_by_reason: list[CleanupReasonCount]
    # As fotos cujos sinais (nitidez e EXIF) ainda não foram calculados.
    missing_signals: int
    # Os limites da última marcação automática (nitidez e lado maior); vazios enquanto nenhuma
    # marcação os gravou, como num banco de antes de eles serem guardados.
    premarked_blur_limit: float | None
    premarked_min_side: int | None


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
    state = cleanup_state()
    rows = session.execute(select(state, func.count()).where(*candidate_photos()).group_by(state))
    counts = {name: count for name, count in rows}
    reasons = session.execute(
        select(InventoryItem.cleanup_reason, func.count())
        .where(*candidate_photos(), state == "auto")
        .group_by(InventoryItem.cleanup_reason)
        .order_by(func.count().desc(), InventoryItem.cleanup_reason)
    )
    last_round = session.scalars(select(CleanupRound)).first()
    return CleanupSummary(
        photos=sum(counts.values()),
        none=counts.get("none", 0),
        auto=counts.get("auto", 0),
        discarded=counts.get("discarded", 0),
        kept=counts.get("kept", 0),
        marked=counts.get("auto", 0) + counts.get("discarded", 0),
        auto_by_reason=[
            CleanupReasonCount(reason=cast(CleanupReason, reason), count=count)
            for reason, count in reasons
        ],
        missing_signals=_count(session, *_missing_signals_condition()),
        premarked_blur_limit=last_round.blur_limit if last_round else None,
        premarked_min_side=last_round.min_side if last_round else None,
    )


def tab_conditions(state: CleanupStateFilter) -> list[ColumnElement[bool]]:
    """As condições das fotos de uma aba: as que a Limpeza mostra e, fora de "all", só as daquele
    estado. A listagem por dias e a seleção da aba inteira partem desta definição."""
    conditions = candidate_photos()
    if state != "all":
        conditions.append(cleanup_state() == state)
    return conditions


def list_days(
    session: Session,
    inbox: str,
    offset: int,
    limit: int,
    state: CleanupStateFilter = "all",
    after: date | None = None,
) -> CleanupDaysPage:
    """Os dias da entrada em ordem, `limit` por vez a partir de `offset`, cada um com as fotos na
    ordem da hora. O dia é o da data de captura da foto; `state` deixa só as fotos daquele estado
    (e só os dias que ainda têm alguma). Com `after`, a página parte do dia seguinte a ele: quem
    percorre a lista enquanto as fotos mudam de estado pede a próxima página pelo último dia que
    já tem, que não se desloca como o `offset`. Os totais são os do estado inteiro."""
    state_expression = cleanup_state()
    conditions = tab_conditions(state)
    day = func.date(InventoryItem.taken_at)
    total_days = session.scalar(select(func.count(func.distinct(day))).where(*conditions)) or 0
    page_conditions = conditions if after is None else [*conditions, day > after.isoformat()]
    page = session.scalars(
        select(day).where(*page_conditions).group_by(day).order_by(day).offset(offset).limit(limit)
    ).all()
    rows = session.execute(
        select(InventoryItem, state_expression)
        .where(*conditions, day.in_(page))
        .order_by(InventoryItem.taken_at, InventoryItem.path)
    )
    by_day: dict[str, list[CleanupPhoto]] = {name: [] for name in page}
    for item, item_state in rows:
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
                state=cast(CleanupState, item_state),
            )
        )
    return CleanupDaysPage(
        total_days=total_days,
        total_photos=_count(session, *conditions),
        days=[CleanupDay(day=date.fromisoformat(name), photos=by_day[name]) for name in page],
    )


def list_tab_decisions(session: Session, state: CleanupStateFilter) -> list[CleanupTabDecision]:
    """Todas as fotos da aba, com a decisão atual de cada uma: a seleção da aba inteira, que vai
    além das fotos já carregadas na rolagem, e o desfazer dela partem daqui."""
    rows = session.execute(
        select(InventoryItem.id, InventoryItem.cleanup_decision)
        .where(*tab_conditions(state))
        .order_by(InventoryItem.taken_at, InventoryItem.path)
    )
    return [
        CleanupTabDecision(item_id=item_id, decision=cast(CleanupDecision | None, decision))
        for item_id, decision in rows
    ]


def set_decision(
    database: StateDatabase, item_ids: Sequence[int], decision: CleanupDecision | None
) -> int:
    """Grava a decisão das fotos da Limpeza (vazia volta a valer a sugestão); devolve quantas
    fotos a Limpeza mostra entre as pedidas. Os ids vão em lotes: o SQLite limita as variáveis
    de uma consulta."""
    shown = 0
    with database.session() as session:
        for start in range(0, len(item_ids), SQL_IN_BATCH):
            batch = item_ids[start : start + SQL_IN_BATCH]
            found = list(
                session.scalars(
                    select(InventoryItem.id).where(*candidate_photos(), InventoryItem.id.in_(batch))
                )
            )
            session.execute(
                update(InventoryItem)
                .where(InventoryItem.id.in_(found))
                .values(cleanup_decision=decision)
            )
            shown += len(found)
        session.commit()
    return shown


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
            remark(
                database,
                config.paths.inbox,
                config.cleanup.blur_limit,
                config.cleanup.min_side,
            )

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
