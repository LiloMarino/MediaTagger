"""A fila, o trabalho em segundo plano e o resumo da classificação em lote, por grupo."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import cast

import httpx
from pydantic import BaseModel
from sqlalchemy import ColumnElement, delete, func, select
from sqlalchemy.orm import Session

from .. import llm
from ..digikam.db import MediaItem
from ..inventory.cleanup import candidate_photos, marked_for_cleanup
from ..inventory.duplicates import marked_items
from ..inventory.models import InventoryItem
from ..inventory.video import middle_frame, spread_frames
from ..jobs import Job, JobContext, JobInfo, Work, info_of
from ..media import MediaError
from ..mediafiles import relative_to_inbox
from ..review.service import approved_media, sync_index
from ..similarity.embedder import EmbedderLoader
from ..similarity.index import Votes
from ..similarity.learning import ItemEmbedding, save_item_vectors
from ..similarity.signal import SimilarSignal, prepare_signal
from ..state import StateDatabase, utc_now
from .batch import GROUPS, BatchGuard, BatchLimits, Clock, eligible_photos
from .calendar import CalendarEntry, CalendarIndex
from .evidence import Candidate, build_candidates, file_origin, query_vectors
from .group_call import (
    DEFAULT_OPTIONS,
    VIDEO_MOSAIC_FRAMES,
    CallOptions,
    GroupRequest,
    GroupResult,
    ModelSettings,
    TagChoices,
    answer_attention,
    ask_group,
)
from .grouping import group_signature, split_by_gap
from .models import ClassificationGroup, GroupMember
from .mosaic import CellSource

# O tanto de ids que uma cláusula `IN` leva por vez.
CHUNK = 500


def local_now() -> datetime:
    return datetime.now()


class ClassificationSummary(BaseModel):
    """As fotos que o lote considera e o que cada uma tem agora; as contagens são de mídias, e os
    grupos têm as próprias."""

    # As fotos elegíveis: presentes, lidas por inteiro e sem marca de duplicata nem de descarte.
    eligible: int
    # Elegíveis em grupo sem resposta, na fila do próximo lote.
    waiting: int
    # As mídias de grupo respondido, por desfecho: com tag da lista, com tag nova, "nenhuma destas"
    # e com falha.
    suggestion: int
    new_tag: int
    none_of_these: int
    failed: int
    # Os grupos pelo tempo de agora e quantos esperam resposta.
    groups: int
    groups_waiting: int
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


def _count(session: Session, *conditions: ColumnElement[bool]) -> int:
    return session.scalar(select(func.count()).select_from(InventoryItem).where(*conditions)) or 0


# --- os grupos pelo tempo ----------------------------------------------------------------------


@dataclass(frozen=True)
class _Entry:
    item_id: int
    content_hash: str
    taken_at: datetime | None


@dataclass(frozen=True)
class TimeGroup:
    """Mídias seguidas no tempo, em ordem; a assinatura é a identidade do grupo."""

    entries: tuple[_Entry, ...]

    @property
    def signature(self) -> str:
        return group_signature((entry.item_id, entry.content_hash) for entry in self.entries)

    @property
    def starts_at(self) -> datetime | None:
        return self.entries[0].taken_at

    @property
    def ends_at(self) -> datetime | None:
        return self.entries[-1].taken_at


def time_groups(session: Session) -> list[TimeGroup]:
    """Os grupos pelo tempo das fotos elegíveis (D5), do mais antigo ao mais novo; a foto sem data
    forma um grupo de uma, depois dos datados."""
    rows = session.execute(
        select(InventoryItem.id, InventoryItem.content_hash, InventoryItem.taken_at)
        .where(*eligible_photos())
        .order_by(InventoryItem.id)
    )
    entries = [
        _Entry(item_id, cast(str, content_hash), taken) for item_id, content_hash, taken in rows
    ]
    return [
        TimeGroup(tuple(group)) for group in split_by_gap(entries, lambda entry: entry.taken_at)
    ]


def _chunks(ids: list[int]) -> list[list[int]]:
    return [ids[start : start + CHUNK] for start in range(0, len(ids), CHUNK)]


def _remove_groups(session: Session, group_ids: list[int]) -> None:
    for chunk in _chunks(group_ids):
        session.execute(delete(GroupMember).where(GroupMember.group_id.in_(chunk)))
        session.execute(delete(ClassificationGroup).where(ClassificationGroup.id.in_(chunk)))


def sync_groups(session: Session, groups: list[TimeGroup]) -> dict[str, int]:
    """Deixa no estado os grupos de agora: o grupo cujos membros e conteúdo não mudaram guarda a
    resposta, o resto sai e os novos entram sem resposta. Devolve o id de cada assinatura."""
    wanted = {group.signature for group in groups}
    existing = {
        signature: group_id
        for signature, group_id in session.execute(
            select(ClassificationGroup.signature, ClassificationGroup.id)
        )
    }
    _remove_groups(session, [gid for sig, gid in existing.items() if sig not in wanted])
    session.flush()
    for group in groups:
        signature = group.signature
        if signature in existing:
            continue
        row = ClassificationGroup(
            signature=signature,
            starts_at=group.starts_at,
            ends_at=group.ends_at,
            media_count=len(group.entries),
        )
        session.add(row)
        session.flush()
        existing[signature] = row.id
        session.add_all(
            GroupMember(
                group_id=row.id,
                item_id=entry.item_id,
                content_hash=entry.content_hash,
                suggested_tags=[],
            )
            for entry in group.entries
        )
    session.commit()
    return existing


def _answered_signatures(session: Session) -> dict[str, str | None]:
    """A assinatura de cada grupo respondido e o desfecho dele."""
    return {
        signature: outcome
        for signature, outcome in session.execute(
            select(ClassificationGroup.signature, ClassificationGroup.outcome).where(
                ClassificationGroup.answered_at.is_not(None)
            )
        )
    }


@dataclass(frozen=True)
class QueuedGroup:
    id: int
    # Quantas mídias o grupo tem: o andamento do trabalho conta mídias.
    size: int


@dataclass(frozen=True)
class ClassificationPlan:
    """A fila de agora: os grupos que ainda esperam resposta, do mais antigo ao mais novo."""

    queue: list[QueuedGroup]
    # As fotos elegíveis e quantas já estão em grupo respondido: o progresso do trabalho conta a
    # unidade inteira, como numa retomada.
    total: int
    done: int


def plan_classification(session: Session) -> ClassificationPlan:
    groups = time_groups(session)
    ids = sync_groups(session, groups)
    answered = _answered_signatures(session)
    queue = [
        QueuedGroup(ids[group.signature], len(group.entries))
        for group in groups
        if group.signature not in answered
    ]
    total = sum(len(group.entries) for group in groups)
    return ClassificationPlan(queue, total, total - sum(group.size for group in queue))


def drop_failures(session: Session) -> None:
    """Tira os grupos com falha: as mídias deles voltam à fila."""
    failed = list(
        session.scalars(
            select(ClassificationGroup.id).where(ClassificationGroup.outcome == "failure")
        )
    )
    _remove_groups(session, failed)
    session.commit()


# --- a pergunta de cada grupo ------------------------------------------------------------------


@dataclass(frozen=True)
class BatchSettings:
    """O que cada chamada ao modelo usa; a lista de tags, o calendário da Biblioteca e a frequência
    das tags no acervo são lidos uma vez por lote. As fotos aprovadas na Revisão, que também são
    referência, são lidas a cada grupo."""

    base_url: str
    model: str
    max_side: int
    timeout: float
    choices: TagChoices
    calendar_index: CalendarIndex
    usage: Mapping[str, int]
    # O ramo de eventos do calendário; o das fotos aprovadas segue o mesmo da Biblioteca.
    events_branch: str | None = None
    options: CallOptions = DEFAULT_OPTIONS


def _store_answer(
    session: Session,
    group_id: int,
    item_ids: list[int],
    result: GroupResult,
    settings: BatchSettings,
    candidates: Sequence[Candidate],
) -> None:
    group = session.get(ClassificationGroup, group_id)
    if group is None:
        return
    group.model = settings.model
    group.calls = result.calls
    group.candidates = [candidate.model_dump() for candidate in candidates]
    group.answered_at = utc_now()
    content_tags: dict[int, str] = {}
    group_tag: str | None = None
    if result.answer is None:
        failure = cast(llm.Failure, result.failure)
        group.outcome = "failure"
        group.failure_reason = failure.reason
        group.raw_text = failure.raw_text
    else:
        answer = result.answer
        content_tags = answer.content_tags
        group.description = answer.description
        group.kind = answer.kind
        group.missing = answer.missing or None
        group.guesses = answer.guesses
        group.alternatives = answer.alternatives
        group.confidence = answer.confidence
        group.attention = answer_attention(answer, candidates)
        group_tag = answer.tag
        if answer.tag is not None:
            group.outcome = "tag"
            group.tag = answer.tag
        elif answer.new_tag is not None:
            group.outcome = "new"
            group.new_branch = answer.new_tag.branch
            group.new_name = answer.new_tag.name
        else:
            group.outcome = "none_of_these"
    members = {
        member.item_id: member
        for member in session.scalars(select(GroupMember).where(GroupMember.group_id == group_id))
    }
    for position, item_id in enumerate(item_ids):
        member = members[item_id]
        content = content_tags.get(position)
        member.content_tag = content
        member.suggested_tags = [tag for tag in (group_tag, content) if tag is not None]


def _cell_source(path: str, kind: str, duration_seconds: float | None) -> CellSource:
    """A imagem da célula de uma mídia: a foto pelo arquivo, o vídeo pelo quadro do meio da duração
    (`None` quando o quadro não sai)."""
    if kind != "video":
        return Path(path)
    try:
        return middle_frame(Path(path), duration_seconds)
    except MediaError:
        return None


def _classify_group(
    database: StateDatabase,
    queued: QueuedGroup,
    settings: BatchSettings,
    signal: SimilarSignal,
    transport: httpx.BaseTransport | None,
) -> llm.Failure | None:
    """Pergunta o grupo e grava a resposta. Devolve a falha do modelo quando houve; com o servidor
    fora do ar (`connection`) nada é gravado e o grupo segue na fila."""
    # A sessão fica fechada durante a chamada ao modelo, que pode levar minutos.
    with database.session() as session:
        group = session.get(ClassificationGroup, queued.id)
        if group is None:
            return None
        starts_at, ends_at = group.starts_at, group.ends_at
        rows = session.execute(
            select(
                InventoryItem.id,
                InventoryItem.path,
                InventoryItem.kind,
                InventoryItem.duration_seconds,
                InventoryItem.size,
                InventoryItem.mtime_ns,
            )
            .join(GroupMember, GroupMember.item_id == InventoryItem.id)
            .where(GroupMember.group_id == queued.id)
            .order_by(InventoryItem.taken_at, InventoryItem.id)
        ).all()
    item_ids = [row.id for row in rows]
    # Um vídeo sozinho no grupo vai em quadros espalhados pela duração; a foto vai pelo arquivo e o
    # vídeo de um grupo com outras mídias, pelo quadro do meio.
    single_video = len(rows) == 1 and rows[0].kind == "video" and bool(rows[0].duration_seconds)
    sources = (
        spread_frames(
            Path(rows[0].path), cast(float, rows[0].duration_seconds), VIDEO_MOSAIC_FRAMES
        )
        if single_video
        else [_cell_source(row.path, row.kind, row.duration_seconds) for row in rows]
    )
    # Os candidatos saem sem o modelo de visão: o voto das fotos parecidas (o índice de agora, com
    # o que a Revisão aprovou até este grupo), o calendário e a frequência das tags no acervo.
    calendar: list[CalendarEntry] = []
    if settings.options.use_calendar:
        with database.session() as session:
            approved = CalendarIndex.build(approved_media(session), settings.events_branch)
        calendar = settings.calendar_index.for_span(starts_at, ends_at, also=approved)
    votes = Votes()
    embeddings: list[ItemEmbedding] = []
    index = signal.current_index()
    if signal.embedder is not None and index is not None:
        queries = query_vectors(signal.embedder, sources, single_video=single_video)
        votes = index.vote([vector for _, vector in queries])
        # Os quadros do vídeo sozinho não são mídias do grupo: só a foto guarda o vetor dela.
        if not single_video:
            embeddings = [
                ItemEmbedding(
                    rows[position].id, rows[position].size, rows[position].mtime_ns, vector
                )
                for position, vector in queries
                if rows[position].kind == "photo"
            ]
    candidates = build_candidates(votes, calendar, settings.usage)
    result = ask_group(
        GroupRequest(
            sources=sources,
            starts_at=starts_at,
            ends_at=ends_at,
            candidates=candidates,
            origin=file_origin([Path(row.path) for row in rows]),
            single_video=single_video,
        ),
        settings.choices,
        ModelSettings(settings.base_url, settings.model, settings.max_side, settings.timeout),
        settings.options,
        transport,
    )
    failure = result.failure
    if failure is not None and failure.error_kind == "connection":
        return failure

    # A resposta vai para o banco assim que sai: uma parada ou uma queda perde no máximo o grupo
    # em curso.
    with database.session() as session:
        _store_answer(session, queued.id, item_ids, result, settings, candidates)
        if signal.embedder is not None:
            save_item_vectors(session, signal.embedder.model_name, embeddings)
        session.commit()
        # A resposta nova pode ter vencido uma aprovação antiga das mesmas mídias.
        sync_index(session, item_ids)
    return failure


@dataclass(frozen=True)
class SimilarSource:
    """O que o sinal das fotos parecidas precisa para nascer: o carregador do modelo de embedding,
    as mídias da Biblioteca e as tags que o modelo pode sugerir."""

    loader: EmbedderLoader
    items: Sequence[MediaItem]
    suggestible: Collection[str]
    # As tags da árvore que o modelo não sugere: o índice as grava para a Revisão deixá-las fora.
    excluded: Collection[str] = ()


PHASE_CLASSIFY = "Classificando os grupos"


def make_work(
    database: StateDatabase,
    plan: ClassificationPlan,
    settings: BatchSettings,
    limits: BatchLimits,
    *,
    clock: Clock,
    transport: httpx.BaseTransport | None,
    similar: SimilarSource | None = None,
) -> Work:
    """O trabalho do lote: o sinal das fotos parecidas (quando ligado) e depois os grupos da fila,
    um por vez, com a parada conferida entre eles."""

    def work(context: JobContext) -> None:
        signal = SimilarSignal()
        if similar is not None:
            signal = prepare_signal(
                context,
                database,
                similar.loader,
                similar.items,
                similar.suggestible,
                similar.excluded,
            )
            if signal.stopped:
                return
            context.begin_phase(PHASE_CLASSIFY, done=plan.done, total=plan.total)
        guard = BatchGuard(context, limits, clock)
        done = plan.done
        for queued in plan.queue:
            if guard.must_stop():
                return
            failure = _classify_group(database, queued, settings, signal, transport)
            if guard.server_unreachable(failure, GROUPS):
                return
            done += queued.size
            context.advance(done)
            if guard.server_in_trouble(failure, GROUPS, media=queued.size):
                return

    return work


# --- o resumo ----------------------------------------------------------------------------------


def _last_job(session: Session) -> JobInfo | None:
    job = session.scalars(
        select(Job).where(Job.kind == "classification").order_by(Job.id.desc())
    ).first()
    return None if job is None else info_of(job)


def summarize(session: Session) -> ClassificationSummary:
    groups = time_groups(session)
    answered = _answered_signatures(session)
    media_by_outcome: dict[str | None, int] = {}
    waiting_groups = waiting_media = 0
    for group in groups:
        signature = group.signature
        if signature in answered:
            outcome = answered[signature]
            media_by_outcome[outcome] = media_by_outcome.get(outcome, 0) + len(group.entries)
        else:
            waiting_groups += 1
            waiting_media += len(group.entries)

    pending_duplicates = (
        session.scalar(
            select(func.count())
            .select_from(InventoryItem)
            .where(
                InventoryItem.kind.in_(("photo", "video")),
                InventoryItem.missing.is_(False),
                InventoryItem.id.in_(marked_items()),
            )
        )
        or 0
    )
    return ClassificationSummary(
        eligible=sum(len(group.entries) for group in groups),
        waiting=waiting_media,
        suggestion=media_by_outcome.get("tag", 0),
        new_tag=media_by_outcome.get("new", 0),
        none_of_these=media_by_outcome.get("none_of_these", 0),
        failed=media_by_outcome.get("failure", 0),
        groups=len(groups),
        groups_waiting=waiting_groups,
        pending_duplicates=pending_duplicates,
        pending_cleanup=_count(session, *candidate_photos(), marked_for_cleanup()),
        last_job=_last_job(session),
    )


def list_failures(session: Session, inbox: str, limit: int) -> list[FailureInfo]:
    rows = session.execute(
        select(InventoryItem.id, InventoryItem.path, ClassificationGroup.failure_reason)
        .join(GroupMember, GroupMember.item_id == InventoryItem.id)
        .join(ClassificationGroup, ClassificationGroup.id == GroupMember.group_id)
        .where(
            *eligible_photos(),
            GroupMember.content_hash == InventoryItem.content_hash,
            ClassificationGroup.outcome == "failure",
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
