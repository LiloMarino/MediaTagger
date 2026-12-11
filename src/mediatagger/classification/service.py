"""A fila, o trabalho em segundo plano e o resumo da classificação em lote."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import cast

import httpx
from pydantic import BaseModel
from sqlalchemy import ColumnElement, delete, exists, func, select
from sqlalchemy.orm import Session

from .. import llm
from ..inventory.models import DuplicateMark, InventoryItem
from ..inventory.service import relative_to_inbox
from ..jobs import Job, JobContext, JobInfo, Work
from ..media import MediaError, prepare_image
from ..state import StateDatabase, utc_now
from .models import ClassificationResult, ResultStatus

# Quantas falhas seguidas do servidor (erro HTTP ou tempo esgotado) encerram o lote.
SERVER_TROUBLE_LIMIT = 3

# O relógio local, sem fuso: o horário de parada é o que o relógio da parede mostra.
Clock = Callable[[], datetime]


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


def _eligible() -> list[ColumnElement[bool]]:
    """As fotos que o lote considera: presentes, lidas por inteiro, com hash de conteúdo e fora
    das marcas de duplicata."""
    return [
        InventoryItem.kind == "photo",
        InventoryItem.missing.is_(False),
        InventoryItem.failure_reason.is_(None),
        InventoryItem.content_hash.is_not(None),
        InventoryItem.id.not_in(select(DuplicateMark.item_id)),
    ]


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
            select(InventoryItem.id).where(*_eligible(), ~_answered()).order_by(InventoryItem.path)
        )
    )
    return ClassificationPlan(queue, _count(session, *_eligible()))


def drop_failures(session: Session) -> None:
    """Tira as falhas da condição de respondidas: as fotos delas voltam à fila."""
    session.execute(delete(ClassificationResult).where(ClassificationResult.status == "failure"))
    session.commit()


@dataclass(frozen=True)
class BatchSettings:
    """O que cada chamada ao modelo usa; a lista de tags é lida uma vez por lote."""

    base_url: str
    model: str
    prompt: str
    max_side: int
    timeout: float
    tag_paths: list[str]


@dataclass(frozen=True)
class BatchLimits:
    """Os limites opcionais do lote, conferidos entre uma foto e outra."""

    max_items: int | None
    # O instante local em que o lote para.
    stop_at: datetime | None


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


def _limit_reason(limits: BatchLimits, classified: int, clock: Clock) -> str | None:
    """O motivo de parar antes da próxima foto; `None` com o lote livre para seguir."""
    if limits.max_items is not None and classified >= limits.max_items:
        return f"Chegou no limite de {limits.max_items} mídias."
    if limits.stop_at is not None and clock() >= limits.stop_at:
        return f"Chegou no horário de parada, {limits.stop_at:%H:%M}."
    return None


def make_work(
    database: StateDatabase,
    plan: ClassificationPlan,
    settings: BatchSettings,
    limits: BatchLimits,
    *,
    clock: Clock,
    transport: httpx.BaseTransport | None,
) -> Work:
    """O trabalho que classifica a fila em ordem, uma foto por vez, parando nos limites."""

    def work(context: JobContext) -> None:
        done = plan.done
        trouble_streak = 0
        for classified, item_id in enumerate(plan.queue):
            # A parada, do pedido ou do limite, vale depois da foto em curso.
            if context.stop_requested:
                return
            reason = _limit_reason(limits, classified, clock)
            if reason is not None:
                context.stop(reason)
                return
            failure = _classify_item(database, item_id, settings, transport)
            if failure is not None and failure.error_kind == "connection":
                context.stop(
                    f"O servidor do modelo não respondeu: {failure.reason}. "
                    "A foto em curso continua na fila."
                )
                return
            done += 1
            context.advance(done)
            # Falhas seguidas do servidor (erro HTTP, tempo esgotado) contam juntas; qualquer outro
            # desfecho zera a contagem.
            if failure is None or failure.error_kind not in llm.SERVER_TROUBLE_KINDS:
                trouble_streak = 0
                continue
            trouble_streak += 1
            if trouble_streak >= SERVER_TROUBLE_LIMIT:
                context.stop(
                    f"O servidor do modelo parece com problema: {SERVER_TROUBLE_LIMIT} fotos "
                    f"seguidas falharam. Último motivo: {failure.reason}."
                )
                return

    return work


def _last_job(session: Session) -> JobInfo | None:
    job = session.scalars(
        select(Job).where(Job.kind == "classification").order_by(Job.id.desc())
    ).first()
    return None if job is None else JobInfo.model_validate(job)


def summarize(session: Session) -> ClassificationSummary:
    eligible = _eligible()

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
            .select_from(DuplicateMark)
            .join(InventoryItem, InventoryItem.id == DuplicateMark.item_id)
            .where(InventoryItem.kind == "photo", InventoryItem.missing.is_(False))
        )
        or 0
    )
    return ClassificationSummary(
        eligible=_count(session, *eligible),
        waiting=_count(session, *eligible, ~_answered()),
        suggestion=count_status("suggestion"),
        none_of_these=count_status("none_of_these"),
        failed=count_status("failure"),
        pending_duplicates=pending_duplicates,
        last_job=_last_job(session),
    )


def list_failures(session: Session, inbox: str, limit: int) -> list[FailureInfo]:
    rows = session.execute(
        select(InventoryItem.id, InventoryItem.path, ClassificationResult.failure_reason)
        .join(ClassificationResult, ClassificationResult.item_id == InventoryItem.id)
        .where(
            *_eligible(),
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
