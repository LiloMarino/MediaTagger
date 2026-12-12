"""Os eventos: fotos seguidas no tempo agrupadas, e a pergunta ao modelo sobre o tipo de cada um."""

import hashlib
import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import cast

import httpx
from pydantic import BaseModel
from sqlalchemy import ColumnElement, delete, func, select, update
from sqlalchemy.orm import Session

from .. import llm
from ..config import EventsConfig
from ..digikam.db import Tag, branch_children
from ..inventory.dates import has_reliable_time
from ..inventory.models import InventoryItem
from ..inventory.thumbnails import thumbnail_path
from ..jobs import JobContext
from ..state import StateDatabase, utc_now
from .batch import EVENTS, BatchGuard, eligible_photos
from .models import Event, EventMember, EventStatus
from .mosaic import build_mosaic

PHASE_EVENTS = "Eventos"
NO_THUMBNAIL_REASON = "Nenhuma miniatura do evento está disponível."
# Na tela, a lista de eventos mostra até este tanto de linhas.
EVENTS_LIMIT = 200
# O mosaico é uma grade de 3 células por lado: cada célula leva um terço do lado maior da imagem.
MOSAIC_CELLS_PER_SIDE = 3


@dataclass(frozen=True)
class EventsSettings:
    """Como a fase de eventos agrupa e o que ela oferece ao modelo."""

    gap: timedelta
    min_photos: int
    # Os nomes dos filhos do ramo de eventos: os tipos que já existem.
    event_types: list[str]


def events_settings(config: EventsConfig, tags: tuple[Tag, ...]) -> EventsSettings | None:
    """A fase de eventos de agora, ou `None` quando ela não roda: sem ramo configurado, ou com um
    ramo que não existe na árvore."""
    branch = (config.branch or "").strip()
    if not branch:
        return None
    event_types = branch_children(tags, branch)
    if event_types is None:
        return None
    return EventsSettings(timedelta(hours=config.gap_hours), config.min_photos, event_types)


@dataclass(frozen=True)
class Candidate:
    """Uma foto com horário confiável, o que a deixa entrar num evento."""

    item_id: int
    content_hash: str
    taken_at: datetime


@dataclass(frozen=True)
class EventGroup:
    """Fotos seguidas, em ordem de tempo."""

    members: tuple[Candidate, ...]

    @property
    def starts_at(self) -> datetime:
        return self.members[0].taken_at

    @property
    def ends_at(self) -> datetime:
        return self.members[-1].taken_at

    @property
    def signature(self) -> str:
        """Identifica os membros e o conteúdo de cada um, na ordem do tempo."""
        pairs = "\n".join(f"{member.item_id}:{member.content_hash}" for member in self.members)
        return hashlib.sha256(pairs.encode()).hexdigest()


def group_candidates(
    candidates: list[Candidate], gap: timedelta, min_photos: int
) -> list[EventGroup]:
    """Em ordem de tempo, um intervalo maior que `gap` entre duas fotos seguidas abre outro grupo
    (o intervalo exatamente igual a `gap` ainda é o mesmo). Grupo com menos de `min_photos` fotos
    não é evento: as fotos dele ficam avulsas."""
    groups: list[list[Candidate]] = []
    for candidate in sorted(candidates, key=lambda c: (c.taken_at, c.item_id)):
        if groups and candidate.taken_at - groups[-1][-1].taken_at <= gap:
            groups[-1].append(candidate)
        else:
            groups.append([candidate])
    return [EventGroup(tuple(group)) for group in groups if len(group) >= min_photos]


def load_candidates(session: Session) -> list[Candidate]:
    """As fotos elegíveis com horário confiável: EXIF, ou nome com data e hora."""
    rows = session.execute(
        select(
            InventoryItem.id,
            InventoryItem.path,
            InventoryItem.content_hash,
            InventoryItem.taken_at,
            InventoryItem.date_source,
        ).where(
            *eligible_photos(),
            InventoryItem.taken_at.is_not(None),
            InventoryItem.date_source.in_(("exif", "filename")),
        )
    )
    return [
        Candidate(item_id, cast(str, content_hash), cast(datetime, taken_at))
        for item_id, path, content_hash, taken_at, date_source in rows
        if has_reliable_time(os.path.basename(path), date_source)
    ]


def current_groups(session: Session, settings: EventsSettings) -> list[EventGroup]:
    return group_candidates(load_candidates(session), settings.gap, settings.min_photos)


def count_unanswered(session: Session, groups: list[EventGroup]) -> int:
    """Quantos dos grupos de agora o modelo ainda precisa responder."""
    answered = set(session.scalars(select(Event.signature).where(Event.answered_at.is_not(None))))
    return sum(1 for group in groups if group.signature not in answered)


def pending_event_count(session: Session, settings: EventsSettings) -> int:
    """Quantos eventos esperam resposta se o lote rodasse agora; a tabela não muda."""
    return count_unanswered(session, current_groups(session, settings))


def sync_events(session: Session, groups: list[EventGroup]) -> None:
    """Deixa a tabela com os grupos de agora. O evento de mesma assinatura fica com a resposta; o
    que mudou é apagado com os membros e refeito, sem resposta."""
    wanted = {group.signature for group in groups}
    stale = [
        event_id
        for event_id, signature in session.execute(select(Event.id, Event.signature))
        if signature not in wanted
    ]
    session.execute(delete(EventMember).where(EventMember.event_id.in_(stale)))
    session.execute(delete(Event).where(Event.id.in_(stale)))
    existing = set(session.scalars(select(Event.signature)))
    for group in groups:
        if group.signature in existing:
            continue
        event = Event(
            signature=group.signature,
            starts_at=group.starts_at,
            ends_at=group.ends_at,
            photo_count=len(group.members),
            is_new=False,
        )
        session.add(event)
        session.flush()
        session.add_all(
            EventMember(event_id=event.id, item_id=member.item_id) for member in group.members
        )
    session.commit()


def drop_event_failures(session: Session) -> None:
    """Tira as falhas da condição de respondidas: os eventos delas voltam à fila."""
    failed = select(Event.id).where(Event.status == "failure")
    session.execute(delete(EventMember).where(EventMember.event_id.in_(failed)))
    session.execute(delete(Event).where(Event.status == "failure"))
    session.commit()


def member_thumbnails(session: Session, event_id: int) -> list[Path]:
    """As miniaturas das fotos do evento, em ordem de tempo."""
    item_ids = session.scalars(
        select(EventMember.item_id)
        .join(InventoryItem, InventoryItem.id == EventMember.item_id)
        .where(EventMember.event_id == event_id)
        .order_by(InventoryItem.taken_at, InventoryItem.id)
    )
    return [thumbnail_path(item_id) for item_id in item_ids]


def event_mosaic(session: Session, event_id: int, max_side: int) -> bytes | None:
    """O mosaico do evento; `None` sem nenhuma miniatura para ele."""
    return build_mosaic(
        member_thumbnails(session, event_id), max(max_side // MOSAIC_CELLS_PER_SIDE, 1)
    )


def _store_answer(
    session: Session, event_id: int, outcome: llm.EventSuggestion | llm.Failure, model: str
) -> None:
    values: dict[str, object]
    if outcome.kind == "failure":
        values = {
            "status": "failure",
            "event_type": None,
            "is_new": False,
            "suggested_name": None,
            "failure_reason": outcome.reason,
            "raw_text": outcome.raw_text,
        }
    else:
        values = {
            "status": "suggestion",
            "event_type": outcome.event_type,
            "is_new": outcome.is_new,
            "suggested_name": outcome.name,
            "failure_reason": None,
            "raw_text": None,
        }
    session.execute(
        update(Event)
        .where(Event.id == event_id)
        .values(**values, model=model, answered_at=utc_now())
    )
    session.commit()


def _ask_event(
    database: StateDatabase,
    event_id: int,
    base_url: str,
    model: str,
    max_side: int,
    timeout: float,
    event_types: list[str],
    transport: httpx.BaseTransport | None,
) -> llm.Failure | None:
    """Pergunta o tipo do evento e grava a resposta. Devolve a falha do modelo quando houve; com o
    servidor fora do ar (`connection`) nada é gravado e o evento segue na fila."""
    # A sessão fica fechada durante a chamada ao modelo, que pode levar minutos.
    with database.session() as session:
        event = session.get(Event, event_id)
        if event is None:
            return None
        starts_at, ends_at = event.starts_at, event.ends_at
        mosaic = event_mosaic(session, event_id, max_side)

    outcome: llm.EventSuggestion | llm.Failure
    if mosaic is None:
        outcome = llm.Failure(kind="failure", reason=NO_THUMBNAIL_REASON, raw_text=None)
    else:
        outcome = llm.suggest_event_type(
            base_url,
            model=model,
            starts_at=starts_at,
            ends_at=ends_at,
            event_types=event_types,
            mosaic_jpeg=mosaic,
            timeout=timeout,
            transport=transport,
        ).outcome
    failure = outcome if outcome.kind == "failure" else None
    if failure is not None and failure.error_kind == "connection":
        return failure

    # A resposta vai para o banco assim que sai: uma parada ou uma queda perde no máximo o evento
    # em curso.
    with database.session() as session:
        _store_answer(session, event_id, outcome, model)
    return failure


def run_events_phase(
    context: JobContext,
    guard: BatchGuard,
    database: StateDatabase,
    settings: EventsSettings,
    *,
    base_url: str,
    model: str,
    max_side: int,
    timeout: float,
    transport: httpx.BaseTransport | None,
) -> None:
    """Refaz o agrupamento e pergunta ao modelo, um evento por vez, os que ainda não têm
    resposta."""
    with database.session() as session:
        sync_events(session, current_groups(session, settings))
        pending = list(
            session.scalars(
                select(Event.id)
                .where(Event.answered_at.is_(None))
                .order_by(Event.starts_at, Event.id)
            )
        )
        total = session.scalar(select(func.count()).select_from(Event)) or 0
    if not pending:
        return

    done = total - len(pending)
    context.begin_phase(PHASE_EVENTS, done=done, total=total)
    for event_id in pending:
        if guard.must_stop():
            return
        failure = _ask_event(
            database,
            event_id,
            base_url,
            model,
            max_side,
            timeout,
            settings.event_types,
            transport,
        )
        if guard.server_unreachable(failure, EVENTS):
            return
        done += 1
        context.advance(done)
        if guard.server_in_trouble(failure, EVENTS):
            return


class EventInfo(BaseModel):
    id: int
    starts_at: datetime
    ends_at: datetime
    photo_count: int
    # Nulo enquanto o modelo não respondeu.
    status: EventStatus | None
    # O tipo escolhido da lista; nulo no tipo novo.
    event_type: str | None
    is_new: bool
    suggested_name: str | None
    failure_reason: str | None


class EventsOverview(BaseModel):
    """Os eventos da última rodada de agrupamento e o que o modelo respondeu para cada um."""

    events: int
    # Eventos que o modelo ainda não respondeu.
    waiting: int
    # Respondidos com um tipo que já existe, com um tipo novo e com falha.
    listed_type: int
    new_type: int
    failed: int
    # As fotos elegíveis, quantas estão em eventos e quantas ficaram avulsas.
    eligible_photos: int
    photos_in_events: int
    standalone_photos: int
    # Os primeiros `EVENTS_LIMIT` eventos, em ordem de tempo.
    items: list[EventInfo]


def summarize_events(session: Session) -> EventsOverview:
    def count_events(*conditions: ColumnElement[bool]) -> int:
        statement = select(func.count()).select_from(Event).where(*conditions)
        return session.scalar(statement) or 0

    eligible = (
        session.scalar(select(func.count()).select_from(InventoryItem).where(*eligible_photos()))
        or 0
    )
    in_events = (
        session.scalar(
            select(func.count())
            .select_from(EventMember)
            .join(InventoryItem, InventoryItem.id == EventMember.item_id)
            .where(*eligible_photos())
        )
        or 0
    )
    items = session.scalars(select(Event).order_by(Event.starts_at, Event.id).limit(EVENTS_LIMIT))
    return EventsOverview(
        events=count_events(),
        waiting=count_events(Event.answered_at.is_(None)),
        listed_type=count_events(Event.status == "suggestion", Event.is_new.is_(False)),
        new_type=count_events(Event.status == "suggestion", Event.is_new.is_(True)),
        failed=count_events(Event.status == "failure"),
        eligible_photos=eligible,
        photos_in_events=in_events,
        standalone_photos=eligible - in_events,
        items=[EventInfo.model_validate(event, from_attributes=True) for event in items],
    )
