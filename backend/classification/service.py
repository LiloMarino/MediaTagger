"""A fila, o trabalho em segundo plano e o resumo da classificação em lote, por grupo."""

import logging
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import NamedTuple, cast

import httpx
import numpy as np
from pydantic import BaseModel
from sqlalchemy import ColumnElement, delete, func, null, select
from sqlalchemy.orm import Session

from .. import config as config_store
from .. import llm
from ..config import ConfigError
from ..digikam.db import MediaItem
from ..inventory.cleanup import candidate_photos, marked_for_cleanup
from ..inventory.duplicates import marked_items
from ..inventory.models import InventoryItem
from ..inventory.video import middle_frame, spread_frames
from ..jobs import Job, JobContext, JobInfo, JobKind, Work, info_of
from ..media import MediaError
from ..mediafiles import relative_to_inbox
from ..review.service import approved_media, heavy_model_candidates, sync_index
from ..similarity.embedder import EmbedderLoader
from ..similarity.index import SimilarIndex, Votes
from ..similarity.learning import current_vector_marks, load_current_vectors
from ..similarity.level_zero import FALLBACK_CUTOFF, ranked_shares, resolved_tag, vote_all
from ..similarity.signal import SimilarSignal, prepare_signal
from ..state import StateDatabase, utc_now
from .batch import GROUPS, BatchGuard, BatchLimits, Clock, eligible_photos
from .calendar import CalendarEntry, CalendarIndex
from .evidence import (
    Candidate,
    build_candidates,
    file_origin,
    level_zero_candidates,
    origin_of_name,
    query_vectors,
)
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
from .grouping import (
    GROUP_GAP,
    GROUP_IMAGE_CUTOFF,
    group_by_time_and_image,
    group_signature,
    split_by_gap,
)
from .models import (
    HEAVY_LEVEL,
    MODEL_LEVEL,
    SIMILAR_LEVEL,
    ClassificationGroup,
    ClassificationLevel,
    GroupMember,
)
from .mosaic import CellSource
from .vectors import compute_vectors

logger = logging.getLogger(__name__)

# O tanto de ids que uma cláusula `IN` leva por vez.
CHUNK = 500

# Os trabalhos que classificam grupos: o lote com o modelo, o nível 0 sozinho e o nível 2.
CLASSIFICATION_KINDS: tuple[JobKind, ...] = ("classification", "level_zero", "level_two")


def local_now() -> datetime:
    return datetime.now()


class ClassificationSummary(BaseModel):
    """As fotos que o lote considera e o que cada uma tem agora; as contagens são de mídias, e os
    grupos têm as próprias."""

    # As fotos elegíveis: presentes, lidas por inteiro e sem marca de duplicata nem de descarte.
    eligible: int
    # A cascata (D14), em mídias e em grupos: o que o nível 0 (as fotos parecidas) resolveu, o que
    # espera o nível 1 (o modelo de visão) e o que o modelo já respondeu, a falha inclusive.
    level_zero: int
    level_zero_groups: int
    waiting: int
    groups_waiting: int
    # As respondidas pelos modelos (o de visão e o maior); o que o modelo maior respondeu é parte
    # delas.
    model_answered: int
    model_answered_groups: int
    heavy_answered: int
    heavy_answered_groups: int
    # O nível 2: se há modelo maior na configuração e os grupos (e as mídias) que ele ainda pode
    # responder, os que o modelo de visão deixou sem resolução.
    has_heavy_model: bool
    heavy_candidate_groups: int
    heavy_candidates: int
    # As mídias que o modelo respondeu, por desfecho: com tag da lista, com tag nova, "nenhuma
    # destas" e com falha.
    suggestion: int
    new_tag: int
    none_of_these: int
    failed: int
    # Os grupos de agora.
    groups: int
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


class _Media(NamedTuple):
    """O que o agrupamento lê de cada mídia elegível."""

    item_id: int
    content_hash: str
    taken_at: datetime | None
    path: str
    kind: str
    has_camera_data: bool | None


def _is_downloaded(media: _Media) -> bool:
    """Print ou mensagem pelo nome, ou foto sem os dados de câmera no EXIF (`None` é "não lido" e
    não conta): o horário dela diz quando chegou, e não do que se trata."""
    return origin_of_name(media.path) is not None or (
        media.kind == "photo" and media.has_camera_data is False
    )


# O último agrupamento, pela entrada que o produziu: o resumo o pede a cada consulta, e a mesma
# entrada dá o mesmo resultado.
_groups_cache: dict[str, tuple[object, tuple[TimeGroup, ...]]] = {}


def time_groups(session: Session, *, by_image: bool) -> list[TimeGroup]:
    """Os grupos das mídias elegíveis, do mais antigo ao mais novo: os grupos pelo tempo (D5) e,
    com `by_image`, cada um dividido pelo que as imagens mostram, e a mídia baixada ou sem data
    agrupada pela imagem com as parecidas de qualquer data (D14); a baixada sem vetor segue no
    grupo pelo tempo dela. Sem `by_image` a mídia sem data
    forma um grupo de uma, depois das datadas."""
    rows = session.execute(
        select(
            InventoryItem.id,
            InventoryItem.content_hash,
            InventoryItem.taken_at,
            InventoryItem.path,
            InventoryItem.kind,
            InventoryItem.has_camera_data,
        )
        .where(*eligible_photos())
        .order_by(InventoryItem.id)
    )
    media = [_Media(*row) for row in rows]
    marks = current_vector_marks(session, *eligible_photos()) if by_image else []
    key = (by_image, GROUP_GAP, GROUP_IMAGE_CUTOFF, tuple(media), tuple(marks))
    cached = _groups_cache.get("last")
    if cached is not None and cached[0] == key:
        return list(cached[1])

    if by_image:
        vectors = load_current_vectors(session, *eligible_photos())
        pieces = group_by_time_and_image(
            media,
            taken_at=lambda item: item.taken_at,
            vector_of=lambda item: vectors.get(item.item_id),
            pooled=lambda item: item.item_id in vectors and _is_downloaded(item),
        )
    else:
        pieces = split_by_gap(media, lambda item: item.taken_at)
    groups = [
        TimeGroup(
            tuple(
                _Entry(item.item_id, cast(str, item.content_hash), item.taken_at) for item in piece
            )
        )
        for piece in pieces
    ]
    _groups_cache["last"] = (key, tuple(groups))
    return groups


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


class _Answered(NamedTuple):
    """O desfecho de um grupo respondido e o nível que o respondeu; o grupo respondido antes de o
    nível ser guardado vale como resposta do modelo."""

    outcome: str | None
    level: int


def _answered_signatures(session: Session) -> dict[str, _Answered]:
    """A assinatura de cada grupo respondido, com o desfecho e o nível dele."""
    return {
        signature: _Answered(outcome, MODEL_LEVEL if level is None else level)
        for signature, outcome, level in session.execute(
            select(
                ClassificationGroup.signature,
                ClassificationGroup.outcome,
                ClassificationGroup.level,
            ).where(ClassificationGroup.answered_at.is_not(None))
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


@dataclass(frozen=True)
class PlanSize:
    """O tamanho da fila de agora, sem gravar nada: grupos que esperam e contagem do trabalho."""

    waiting_groups: int
    total: int
    done: int


def measure_plan(session: Session, *, by_image: bool) -> PlanSize:
    groups = time_groups(session, by_image=by_image)
    answered = _answered_signatures(session)
    waiting = sum(len(group.entries) for group in groups if group.signature not in answered)
    total = sum(len(group.entries) for group in groups)
    return PlanSize(
        sum(1 for group in groups if group.signature not in answered), total, total - waiting
    )


def plan_classification(session: Session, *, by_image: bool) -> ClassificationPlan:
    groups = time_groups(session, by_image=by_image)
    ids = sync_groups(session, groups)
    answered = _answered_signatures(session)
    queue = [
        QueuedGroup(ids[group.signature], len(group.entries))
        for group in groups
        if group.signature not in answered
    ]
    total = sum(len(group.entries) for group in groups)
    return ClassificationPlan(queue, total, total - sum(group.size for group in queue))


def image_groups_enabled() -> bool:
    """Os grupos pela imagem valem enquanto o sinal das fotos parecidas está ligado."""
    try:
        return config_store.load_config().classification.similar_photos
    except ConfigError:
        return False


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


# As colunas que só a resposta do modelo preenche e que a resposta seguinte do mesmo grupo refaz.
_ANSWER_COLUMNS = (
    "tag",
    "new_branch",
    "new_name",
    "ideal_tag",
    "added_tags",
    "description",
    "failure_reason",
    "raw_text",
    "kind",
    "missing",
    "guesses",
    "alternatives",
    "confidence",
    "attention",
)


def _store_answer(
    session: Session,
    group_id: int,
    item_ids: list[int],
    result: GroupResult,
    settings: BatchSettings,
    candidates: Sequence[Candidate],
    level: ClassificationLevel = MODEL_LEVEL,
) -> None:
    group = session.get(ClassificationGroup, group_id)
    if group is None:
        return
    # A resposta nova vale sozinha: o que a anterior deixou no grupo sai com ela.
    for column in _ANSWER_COLUMNS:
        setattr(group, column, null())
    group.level = level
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
        group.ideal_tag = answer.ideal_tag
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


def _stored_vectors(database: StateDatabase, item_ids: Sequence[int]) -> dict[int, np.ndarray]:
    """Os vetores válidos já gravados das mídias do grupo, pela posição delas em `item_ids`."""
    with database.session() as session:
        vectors = load_current_vectors(session, InventoryItem.id.in_(item_ids))
    return {
        position: vectors[item_id]
        for position, item_id in enumerate(item_ids)
        if item_id in vectors
    }


class GroupDecidedMeanwhile(Exception):
    """O grupo ganhou uma decisão na Revisão enquanto o modelo maior respondia: a resposta nova não
    é gravada e o grupo fica como está."""


def _classify_group(
    database: StateDatabase,
    queued: QueuedGroup,
    settings: BatchSettings,
    signal: SimilarSignal,
    transport: httpx.BaseTransport | None,
    level: ClassificationLevel = MODEL_LEVEL,
) -> llm.Failure | None:
    """Pergunta o grupo e grava a resposta no `level`. Devolve a falha do modelo quando houve; com o
    servidor fora do ar (`connection`) nada é gravado e o grupo segue na fila. Do modelo maior, a
    falha também não grava: o grupo fica com a resposta do nível 1. A resposta do modelo maior só
    entra com o grupo ainda sem resolução; um grupo decidido na Revisão no meio da chamada levanta
    `GroupDecidedMeanwhile`."""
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
    index = signal.current_index()
    if signal.embedder is not None and index is not None:
        # O vetor gravado na fase dos vetores vale para a mídia inteira; o vídeo sozinho vai em
        # quadros, que o embedder calcula.
        stored = {} if single_video else _stored_vectors(database, item_ids)
        queries = query_vectors(signal.embedder, sources, single_video=single_video, known=stored)
        votes = index.vote([vector for _, vector in queries])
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
    if failure is not None and (failure.error_kind == "connection" or level == HEAVY_LEVEL):
        return failure

    # A resposta vai para o banco assim que sai: uma parada ou uma queda perde no máximo o grupo
    # em curso.
    with database.session() as session:
        if level == HEAVY_LEVEL and all(
            group.id != queued.id for group in heavy_model_candidates(session)
        ):
            raise GroupDecidedMeanwhile
        _store_answer(session, queued.id, item_ids, result, settings, candidates, level)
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
    settings: BatchSettings,
    limits: BatchLimits,
    *,
    clock: Clock,
    transport: httpx.BaseTransport | None,
    similar: SimilarSource | None = None,
    cutoff: float = FALLBACK_CUTOFF,
) -> Work:
    """O trabalho do lote: o sinal das fotos parecidas e o vetor de cada mídia da entrada (quando
    ligado), o nível 0 sobre a fila e depois os grupos que sobraram, um por vez, com a parada
    conferida entre eles."""

    def work(context: JobContext) -> None:
        signal = SimilarSignal()
        by_image = similar is not None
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
            if signal.embedder is not None and not compute_vectors(
                context, database, signal.embedder
            ):
                return
        # Os grupos se formam com todos os vetores da execução já gravados: a assinatura de um
        # grupo não muda no meio do lote.
        with database.session() as session:
            plan = plan_classification(session, by_image=by_image)
        done = plan.done
        queue = plan.queue
        # O nível 0 vem antes do modelo: o que o voto resolve não chega a ele.
        if signal.current_index() is not None:
            resolved = _apply_level_zero(context, database, plan, signal, cutoff)
            if resolved is None:
                return
            done += sum(queued.size for queued in plan.queue if queued.id in resolved)
            queue = [queued for queued in plan.queue if queued.id not in resolved]
        if similar is not None:
            context.begin_phase(PHASE_CLASSIFY, done=done, total=plan.total)
        guard = BatchGuard(context, limits, clock)
        for queued in queue:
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


def heavy_queue(session: Session) -> list[QueuedGroup]:
    """Os grupos que o modelo maior ainda pode responder: os sem resolução que só o modelo de
    visão respondeu. O grupo que o modelo maior respondeu não volta para ele."""
    return [QueuedGroup(group.id, group.media) for group in heavy_model_candidates(session)]


def make_heavy_work(
    database: StateDatabase,
    settings: BatchSettings,
    limits: BatchLimits,
    *,
    clock: Clock,
    transport: httpx.BaseTransport | None,
    similar: SimilarSource | None = None,
) -> Work:
    """O trabalho do nível 2: o modelo maior responde, um de cada vez, os grupos sem resolução do
    modelo de visão, com a parada conferida entre eles. A resposta nova substitui a do nível 1; o
    grupo que o modelo maior não respondeu, ou que a Revisão decidiu durante o lote, fica com a
    resposta anterior, e o aviso da tarefa diz quantos foram."""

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
        with database.session() as session:
            queue = heavy_queue(session)
        guard = BatchGuard(context, limits, clock)
        done = 0
        failed: list[str] = []
        decided = 0
        for queued in queue:
            if guard.must_stop():
                break
            try:
                failure = _classify_group(
                    database, queued, settings, signal, transport, level=HEAVY_LEVEL
                )
            except GroupDecidedMeanwhile:
                decided += 1
                done += queued.size
                context.advance(done)
                continue
            if guard.server_unreachable(failure, GROUPS):
                break
            if failure is not None:
                logger.warning(
                    "O modelo maior não respondeu o grupo %s: %s", queued.id, failure.reason
                )
                failed.append(failure.reason)
            done += queued.size
            context.advance(done)
            if guard.server_in_trouble(failure, GROUPS, media=queued.size):
                break
        notices: list[str] = []
        if failed:
            notices.append(
                f"O modelo maior não respondeu {_groups_text(len(failed))}, que ficaram com a "
                f"resposta do modelo de visão. Último motivo: {failed[-1]}."
            )
        if decided:
            notices.append(
                f"{_groups_text(decided).capitalize()} "
                + (
                    "foi decidido na Revisão durante o lote e ficou como estava."
                    if decided == 1
                    else "foram decididos na Revisão durante o lote e ficaram como estavam."
                )
            )
        if notices:
            # O aviso do sinal das fotos parecidas segue junto: a tarefa guarda um só.
            context.note(" ".join(([] if signal.note is None else [signal.note]) + notices))

    return work


def _groups_text(count: int) -> str:
    return f"{count} grupo" if count == 1 else f"{count} grupos"


PHASE_SIMILAR = "Classificando pelas fotos parecidas"


class GroupVote(NamedTuple):
    """O voto das fotos parecidas sobre um grupo: as mídias dele, o voto, quantas mídias foram
    consulta e a tag que ganha no corte (nula quando nenhuma ganha)."""

    item_ids: list[int]
    votes: Votes
    queries: int
    tag: str | None


def vote_group(
    database: StateDatabase, group_id: int, index: SimilarIndex, cutoff: float
) -> GroupVote | None:
    """O voto do índice sobre as mídias do grupo e a tag que o corte resolve; nulo quando
    nenhuma mídia do grupo tem vetor gravado."""
    with database.session() as session:
        item_ids = list(
            session.scalars(
                select(GroupMember.item_id)
                .where(GroupMember.group_id == group_id)
                .order_by(GroupMember.item_id)
            )
        )
        vectors = load_current_vectors(session, InventoryItem.id.in_(item_ids))
    queries = [vectors[item_id] for item_id in item_ids if item_id in vectors]
    if not queries:
        return None
    votes = vote_all(index, queries)
    return GroupVote(item_ids, votes, len(queries), resolved_tag(ranked_shares(votes), cutoff))


def _resolve_by_similar_photos(
    database: StateDatabase, queued: QueuedGroup, signal: SimilarSignal, cutoff: float
) -> bool:
    """Grava a resposta do nível 0 quando as fotos parecidas resolvem o grupo no corte; o grupo sem
    vetor, sem índice ou sem voto segue esperando o modelo. Devolve se o grupo foi resolvido."""
    index = signal.current_index()
    if index is None:
        return False
    vote = vote_group(database, queued.id, index, cutoff)
    if vote is None or vote.tag is None:
        return False
    with database.session() as session:
        group = session.get(ClassificationGroup, queued.id)
        if group is None:
            return False
        answer_by_similar_photos(session, group, vote.tag, vote.votes, vote.queries)
        # A resposta nova pode ter vencido uma aprovação antiga das mesmas mídias.
        sync_index(session, vote.item_ids)
    return True


def answer_by_similar_photos(
    session: Session, group: ClassificationGroup, tag: str, votes: Votes, queries: int
) -> None:
    """Grava no grupo a resposta do nível 0: a tag que o voto resolveu, com os candidatos e o
    motivo, e a mesma tag como sugestão de cada mídia."""
    group.level = SIMILAR_LEVEL
    group.outcome = "tag"
    group.tag = tag
    group.kind = "existing"
    group.confidence = "high"
    group.candidates = [
        candidate.model_dump() for candidate in level_zero_candidates(votes, tag, queries)
    ]
    group.answered_at = utc_now()
    for member in session.scalars(select(GroupMember).where(GroupMember.group_id == group.id)):
        member.content_tag = None
        member.suggested_tags = [tag]
    session.commit()


def _apply_level_zero(
    context: JobContext,
    database: StateDatabase,
    plan: ClassificationPlan,
    signal: SimilarSignal,
    cutoff: float,
) -> set[int] | None:
    """O nível 0 sobre a fila do plano, com a parada conferida entre os grupos. Devolve os ids dos
    grupos que o voto resolveu, ou None quando a parada foi pedida."""
    context.begin_phase(PHASE_SIMILAR, done=plan.done, total=plan.total)
    done = plan.done
    resolved: set[int] = set()
    for queued in plan.queue:
        if context.stop_requested:
            return None
        if _resolve_by_similar_photos(database, queued, signal, cutoff):
            resolved.add(queued.id)
        done += queued.size
        context.advance(done)
    return resolved


def make_similar_work(database: StateDatabase, similar: SimilarSource, cutoff: float) -> Work:
    """O trabalho do nível 0: o sinal das fotos parecidas, o vetor de cada mídia da entrada e os
    grupos da fila, resolvidos pelo voto no corte; o que o voto não resolve segue para o modelo."""

    def work(context: JobContext) -> None:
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
        if signal.embedder is not None and not compute_vectors(context, database, signal.embedder):
            return
        with database.session() as session:
            plan = plan_classification(session, by_image=True)
        _apply_level_zero(context, database, plan, signal, cutoff)

    return work


# --- o resumo ----------------------------------------------------------------------------------


def _last_job(session: Session) -> JobInfo | None:
    job = session.scalars(
        select(Job).where(Job.kind.in_(CLASSIFICATION_KINDS)).order_by(Job.id.desc())
    ).first()
    return None if job is None else info_of(job)


def heavy_model_set() -> bool:
    """Há modelo maior na configuração: o nível 2 só existe com ele."""
    try:
        return bool(config_store.load_config().classification.heavy_model.strip())
    except ConfigError:
        return False


def summarize(session: Session, *, by_image: bool, has_heavy_model: bool) -> ClassificationSummary:
    groups = time_groups(session, by_image=by_image)
    answered = _answered_signatures(session)
    media_by_outcome: dict[str | None, int] = {}
    waiting_groups = waiting_media = 0
    level_zero_groups = level_zero_media = model_groups = model_media = 0
    heavy_groups = heavy_media = 0
    for group in groups:
        signature = group.signature
        size = len(group.entries)
        if signature not in answered:
            waiting_groups += 1
            waiting_media += size
        elif answered[signature].level == SIMILAR_LEVEL:
            level_zero_groups += 1
            level_zero_media += size
        else:
            outcome = answered[signature].outcome
            media_by_outcome[outcome] = media_by_outcome.get(outcome, 0) + size
            model_groups += 1
            model_media += size
            if answered[signature].level == HEAVY_LEVEL:
                heavy_groups += 1
                heavy_media += size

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
    candidates = heavy_queue(session)
    return ClassificationSummary(
        eligible=sum(len(group.entries) for group in groups),
        level_zero=level_zero_media,
        level_zero_groups=level_zero_groups,
        waiting=waiting_media,
        groups_waiting=waiting_groups,
        model_answered=model_media,
        model_answered_groups=model_groups,
        heavy_answered=heavy_media,
        heavy_answered_groups=heavy_groups,
        has_heavy_model=has_heavy_model,
        heavy_candidate_groups=len(candidates),
        heavy_candidates=sum(queued.size for queued in candidates),
        suggestion=media_by_outcome.get("tag", 0),
        new_tag=media_by_outcome.get("new", 0),
        none_of_these=media_by_outcome.get("none_of_these", 0),
        failed=media_by_outcome.get("failure", 0),
        groups=len(groups),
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
