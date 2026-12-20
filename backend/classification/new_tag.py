"""O nível 0 depois de uma tag nova: a tag que a Revisão aprovou e o digiKam ainda não tem vale
para os grupos ainda não revisados em que as fotos parecidas a escolhem, e a que a Revisão retirou
deixa os grupos em que só o voto antigo a trazia."""

from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..evaluation.level_zero import automatic_cutoff
from ..jobs import JobContext, Prepare, Prepared, Work
from ..review.service import unreviewed_group_ids
from ..similarity.embedder import EMBEDDING_MODEL
from ..similarity.index import SimilarIndex, index_marker, load_index
from ..similarity.signal import IndexCache
from ..state import StateDatabase
from ..tagpaths import normalize_tag_path
from .evidence import AddedTag, level_zero_reason
from .models import HEAVY_LEVEL, MODEL_LEVEL, ClassificationGroup, GroupMember
from .service import GroupVote, answer_by_similar_photos, vote_group

PHASE = "Revendo os grupos pelas fotos parecidas"
NO_INDEX_REASON = "as fotos parecidas ainda não têm foto com tag para comparar"
# O desfecho em que o modelo respondeu o grupo; a falha não é resposta.
MODEL_OUTCOMES = ("tag", "new", "none_of_these")


def _holds(tag: str, group: ClassificationGroup) -> bool:
    return any(
        normalize_tag_path(entry["tag"]) == normalize_tag_path(tag)
        for entry in group.added_tags or []
    )


def _answered_by_model(group: ClassificationGroup) -> bool:
    return group.level in (MODEL_LEVEL, HEAVY_LEVEL) and group.outcome in MODEL_OUTCOMES


def _add(session: Session, group: ClassificationGroup, tag: str, vote: GroupVote) -> bool:
    """Acrescenta a tag ao grupo. O grupo que o modelo respondeu guarda a tag junto das sugestões
    dele; o que ficou sem resposta do modelo passa a ser do nível 0. Devolve se o grupo mudou."""
    members = list(session.scalars(select(GroupMember).where(GroupMember.group_id == group.id)))
    if all(tag in member.suggested_tags for member in members):
        return False
    added = AddedTag(tag=tag, reason=level_zero_reason(tag, vote.votes, vote.queries))
    if _answered_by_model(group):
        for member in members:
            member.suggested_tags = list(dict.fromkeys([*member.suggested_tags, tag]))
        session.commit()
    else:
        _clear_model_answer(group)
        answer_by_similar_photos(session, group, tag, vote.votes, vote.queries)
    group.added_tags = [*(group.added_tags or []), added.model_dump()]
    session.commit()
    return True


def _clear_model_answer(group: ClassificationGroup) -> None:
    group.failure_reason = None
    group.raw_text = None
    group.model = None
    group.calls = None


def _remove(session: Session, group: ClassificationGroup, tag: str) -> None:
    """Tira do grupo a tag que o voto não sustenta mais; o grupo que virou do nível 0 só por ela
    volta a esperar resposta."""
    key = normalize_tag_path(tag)
    members = list(session.scalars(select(GroupMember).where(GroupMember.group_id == group.id)))
    became_similar = (
        group.level == 0 and group.tag is not None and normalize_tag_path(group.tag) == key
    )
    for member in members:
        if became_similar:
            member.suggested_tags = []
        else:
            member.suggested_tags = [
                t for t in member.suggested_tags if normalize_tag_path(t) != key
            ]
    remaining = [
        entry for entry in group.added_tags or [] if normalize_tag_path(entry["tag"]) != key
    ]
    group.added_tags = remaining or None
    if became_similar:
        group.level = None
        group.outcome = None
        group.tag = None
        group.kind = None
        group.confidence = None
        group.candidates = None
        group.answered_at = None
    session.commit()


Change = Literal["entered", "left"]


def _revisit(
    database: StateDatabase, group_id: int, tag: str, index: SimilarIndex, cutoff: float
) -> Change | None:
    """Confere o grupo contra o voto de agora: devolve "entered" quando a tag entrou, "left" quando
    saiu e nulo quando o grupo ficou como estava."""
    vote = vote_group(database, group_id, index, cutoff)
    leads = (
        vote is not None
        and vote.tag is not None
        and normalize_tag_path(vote.tag) == normalize_tag_path(tag)
    )
    with database.session() as session:
        group = session.get(ClassificationGroup, group_id)
        if group is None:
            return None
        if _holds(tag, group):
            if leads:
                return None
            _remove(session, group, tag)
            return "left"
        if leads and vote is not None and vote.tag is not None and group.level != 0:
            return "entered" if _add(session, group, vote.tag, vote) else None
    return None


def _summary(tag: str, entered: int, left: int) -> str:
    parts: list[str] = []
    if entered:
        parts.append(f"{tag} entrou em {_groups(entered)} pelas fotos parecidas")
    if left:
        parts.append(f"{tag} saiu de {_groups(left)}")
    return "; ".join(parts) if parts else "Nenhum grupo mudou."


def _groups(count: int) -> str:
    return "1 grupo" if count == 1 else f"{count} grupos"


def _make_work(database: StateDatabase, tag: str, group_ids: list[int], cutoff: float) -> Work:
    def work(context: JobContext) -> None:
        index = load_index(database, EMBEDDING_MODEL)
        if index.size == 0:
            context.note(f"Nenhum grupo mudou: {NO_INDEX_REASON}.")
            return
        cache = IndexCache(
            database, EMBEDDING_MODEL, index, index_marker(database, EMBEDDING_MODEL)
        )
        entered = left = 0
        for done, group_id in enumerate(group_ids, start=1):
            if context.stop_requested:
                return
            change = _revisit(database, group_id, tag, cache.current(), cutoff)
            entered += change == "entered"
            left += change == "left"
            context.advance(done)
        context.note(_summary(tag, entered, left))

    return work


def level_zero_for_tag(database: StateDatabase, tag: str) -> Prepare:
    """O pedido à fila: na vez dele, os grupos ainda não revisados e o corte de então."""

    def prepare() -> Prepared:
        with database.session() as session:
            cutoff = automatic_cutoff(session)
            group_ids = unreviewed_group_ids(session)
        return Prepared(
            total=len(group_ids), work=_make_work(database, tag, group_ids, cutoff), phase=PHASE
        )

    return prepare
