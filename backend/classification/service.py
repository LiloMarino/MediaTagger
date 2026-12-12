"""A fila, o trabalho em segundo plano e o resumo da classificação em lote."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import cast

import httpx
from pydantic import BaseModel
from sqlalchemy import ColumnElement, delete, exists, func, select
from sqlalchemy.orm import Session

from .. import llm
from ..inventory.cleanup import candidate_photos, marked_for_cleanup
from ..inventory.duplicates import marked_items
from ..inventory.models import InventoryItem
from ..jobs import Job, JobContext, JobInfo, Work, info_of
from ..media import MediaError, prepare_image
from ..mediafiles import relative_to_inbox
from ..state import StateDatabase, utc_now
from .batch import PHOTOS, BatchGuard, BatchLimits, Clock, eligible_photos
from .events import EventsSettings, drop_event_failures, run_events_phase
from .models import ClassificationResult, ResultStatus

PHASE_PHOTOS = "Fotos"


def local_now() -> datetime:
    return datetime.now()


class ClassificationSummary(BaseModel):
    """As fotos que o lote considera, e o que cada uma tem agora."""

    # As fotos elegíveis: presentes, lidas por inteiro e sem marca de duplicata.
    eligible: int
    # Elegíveis sem resposta, na fila do próximo lote.
    waiting: int
    suggestion: int
    none_of_these: int
    failed: int
    # Fotos marcadas como duplicata e ainda na entrada: o lote as pula.
    pending_duplicates: int
    # Fotos marcadas para descarte na Limpeza e ainda na entrada: o lote as pula até alguém decidir.
    pending_cleanup: int
    # O trabalho de classificação mais recente, rodando ou terminado.
    last_job: JobInfo | None


class FailureInfo(BaseModel):
    item_id: int
    # O caminho a partir da pasta de entrada; fora dela, o caminho inteiro.
    relative_path: str
    reason: str


def next_stop_time(stop_at: str, now: datetime) -> datetime:
    """A próxima vez que o relógio local mostra `stop_at` ("HH:MM"): hoje, se ainda não chegou,
    senão amanhã."""
    hour, minute = (int(part) for part in stop_at.split(":"))
    today = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return today if today > now else today + timedelta(days=1)


def _answered() -> ColumnElement[bool]:
    """A foto tem resposta de quando o conteúdo era o de agora."""
    return exists().where(
        ClassificationResult.item_id == InventoryItem.id,
        ClassificationResult.content_hash == InventoryItem.content_hash,
    )


def _count(session: Session, *conditions: ColumnElement[bool]) -> int:
    return session.scalar(select(func.count()).select_from(InventoryItem).where(*conditions)) or 0


@dataclass(frozen=True)
class ClassificationPlan:
    """A fila de agora: o que ainda espera resposta, na ordem do caminho."""

    queue: list[int]
    # As fotos elegíveis e quantas já têm resposta: o progresso do trabalho conta a unidade
    # inteira, como numa retomada.
    total: int

    @property
    def done(self) -> int:
        return self.total - len(self.queue)


def plan_classification(session: Session) -> ClassificationPlan:
    queue = list(
        session.scalars(
            select(InventoryItem.id)
            .where(*eligible_photos(), ~_answered())
            .order_by(InventoryItem.path)
        )
    )
    return ClassificationPlan(queue, _count(session, *eligible_photos()))


def drop_failures(session: Session) -> None:
    """Tira as falhas da condição de respondidas: as fotos e os eventos delas voltam à fila."""
    session.execute(delete(ClassificationResult).where(ClassificationResult.status == "failure"))
    session.commit()
    drop_event_failures(session)


@dataclass(frozen=True)
class BatchSettings:
    """O que cada chamada ao modelo usa; a lista de tags é lida uma vez por lote."""

    base_url: str
    model: str
    prompt: str
    max_side: int
    timeout: float
    tag_paths: list[str]


def _outcome_row(
    item_id: int, content_hash: str, model: str, outcome: llm.Suggestion | llm.Failure
) -> ClassificationResult:
    if outcome.kind == "failure":
        return ClassificationResult(
            item_id=item_id,
            content_hash=content_hash,
            status="failure",
            suggested_tags=[],
            failure_reason=outcome.reason,
            raw_text=outcome.raw_text,
            model=model,
            classified_at=utc_now(),
        )
    none_of_these = outcome.tags == [llm.NONE_OF_THESE]
    status: ResultStatus = "none_of_these" if none_of_these else "suggestion"
    return ClassificationResult(
        item_id=item_id,
        content_hash=content_hash,
        status=status,
        suggested_tags=[] if none_of_these else outcome.tags,
        description=outcome.description,
        model=model,
        classified_at=utc_now(),
    )


def _classify_item(
    database: StateDatabase,
    item_id: int,
    settings: BatchSettings,
    transport: httpx.BaseTransport | None,
) -> llm.Failure | None:
    """Classifica e grava a resposta. Devolve a falha do modelo quando houve; com o servidor fora
    do ar (`connection`) nada é gravado e a foto segue na fila."""
    # A sessão fica fechada durante a chamada ao modelo, que pode levar minutos.
    with database.session() as session:
        row = session.execute(
            select(InventoryItem.path, InventoryItem.content_hash).where(
                InventoryItem.id == item_id
            )
        ).first()
    if row is None or row.content_hash is None:
        return None
    path, content_hash = row.path, row.content_hash

    result: ClassificationResult
    failure: llm.Failure | None = None
    try:
        image_jpeg = prepare_image(Path(path), settings.max_side)
    except MediaError as error:
        failure = llm.Failure(kind="failure", reason=str(error), raw_text=None)
        result = _outcome_row(item_id, content_hash, settings.model, failure)
    else:
        classification = llm.classify_image(
            settings.base_url,
            model=settings.model,
            prompt=settings.prompt,
            tag_paths=settings.tag_paths,
            image_jpeg=image_jpeg,
            timeout=settings.timeout,
            transport=transport,
        )
        if classification.outcome.kind == "failure":
            failure = classification.outcome
            if failure.error_kind == "connection":
                return failure
        result = _outcome_row(item_id, content_hash, settings.model, classification.outcome)

    # A resposta vai para o banco assim que sai: uma parada ou uma queda perde no máximo a foto
    # em curso.
    with database.session() as session:
        session.execute(delete(ClassificationResult).where(ClassificationResult.item_id == item_id))
        session.add(result)
        session.commit()
    return failure


def _run_photos(
    context: JobContext,
    guard: BatchGuard,
    database: StateDatabase,
    plan: ClassificationPlan,
    settings: BatchSettings,
    transport: httpx.BaseTransport | None,
) -> bool:
    """Classifica a fila em ordem, uma foto por vez. Devolve se a fila chegou ao fim."""
    done = plan.done
    for item_id in plan.queue:
        if guard.must_stop():
            return False
        failure = _classify_item(database, item_id, settings, transport)
        if guard.server_unreachable(failure, PHOTOS):
            return False
        done += 1
        context.advance(done)
        if guard.server_in_trouble(failure, PHOTOS):
            return False
    return True


def make_work(
    database: StateDatabase,
    plan: ClassificationPlan,
    settings: BatchSettings,
    limits: BatchLimits,
    *,
    events: EventsSettings | None,
    clock: Clock,
    transport: httpx.BaseTransport | None,
) -> Work:
    """O trabalho do lote: as fotos da fila e, com a fila zerada nesta rodada, os eventos. A fase
    de eventos só existe com o ramo de eventos configurado (`events`)."""

    def work(context: JobContext) -> None:
        guard = BatchGuard(context, limits, clock)
        if not _run_photos(context, guard, database, plan, settings, transport):
            return
        if events is not None:
            run_events_phase(
                context,
                guard,
                database,
                events,
                base_url=settings.base_url,
                model=settings.model,
                max_side=settings.max_side,
                timeout=settings.timeout,
                transport=transport,
            )

    return work


def _last_job(session: Session) -> JobInfo | None:
    job = session.scalars(
        select(Job).where(Job.kind == "classification").order_by(Job.id.desc())
    ).first()
    return None if job is None else info_of(job)


def summarize(session: Session) -> ClassificationSummary:
    eligible = eligible_photos()

    def count_status(status: ResultStatus) -> int:
        return (
            session.scalar(
                select(func.count())
                .select_from(ClassificationResult)
                .join(InventoryItem, InventoryItem.id == ClassificationResult.item_id)
                .where(
                    *eligible,
                    ClassificationResult.content_hash == InventoryItem.content_hash,
                    ClassificationResult.status == status,
                )
            )
            or 0
        )

    pending_duplicates = (
        session.scalar(
            select(func.count())
            .select_from(InventoryItem)
            .where(
                InventoryItem.kind == "photo",
                InventoryItem.missing.is_(False),
                InventoryItem.id.in_(marked_items()),
            )
        )
        or 0
    )
    pending_cleanup = _count(session, *candidate_photos(), marked_for_cleanup())
    return ClassificationSummary(
        eligible=_count(session, *eligible),
        waiting=_count(session, *eligible, ~_answered()),
        suggestion=count_status("suggestion"),
        none_of_these=count_status("none_of_these"),
        failed=count_status("failure"),
        pending_duplicates=pending_duplicates,
        pending_cleanup=pending_cleanup,
        last_job=_last_job(session),
    )


def list_failures(session: Session, inbox: str, limit: int) -> list[FailureInfo]:
    rows = session.execute(
        select(InventoryItem.id, InventoryItem.path, ClassificationResult.failure_reason)
        .join(ClassificationResult, ClassificationResult.item_id == InventoryItem.id)
        .where(
            *eligible_photos(),
            ClassificationResult.content_hash == InventoryItem.content_hash,
            ClassificationResult.status == "failure",
        )
        .order_by(InventoryItem.path)
        .limit(limit)
    )
    return [
        FailureInfo(
            item_id=item_id,
            relative_path=relative_to_inbox(path, inbox),
            reason=cast(str, reason),
        )
        for item_id, path, reason in rows
    ]
