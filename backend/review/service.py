"""A revisão: quem entra, os grupos da tela, as ações sobre as fotos e as tags finais que a
gravação dos sidecars lê."""

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, NamedTuple, Self, cast

from pydantic import BaseModel, Field, computed_field, model_validator
from sqlalchemy import ColumnElement, Label, Select, and_, case, func, or_, select, true
from sqlalchemy.orm import Session

from ..classification.batch import eligible_photos
from ..classification.evidence import AddedTag, AnswerKind, Candidate, Confidence
from ..classification.group_call import KIND_COMPLEMENT, MAX_NEW_TAG_NAME_LENGTH
from ..classification.models import (
    HEAVY_LEVEL,
    MODEL_LEVEL,
    ClassificationGroup,
    ClassificationLevel,
    GroupMember,
    GroupOutcome,
)
from ..inventory.models import InventoryItem
from ..mediafiles import MediaKind, relative_to_inbox
from ..similarity import learning
from ..state import StateDatabase
from ..tagpaths import clean_tag_path, find_tag, normalize_tag_path, tag_index
from .models import PhotoReview, RefusedTag

# O estado de uma foto na tela: o gravado (`edited`, `approved`) ou `to_review`, sem decisão ou com
# a decisão vencida.
PhotoState = Literal["to_review", "edited", "approved"]
# O recorte das fotos de um grupo: "A revisar" junta `to_review` e `edited`; `all` não recorta.
PhotoFilter = Literal["pending", "approved", "all"]
# A situação de um grupo na tela, uma só por grupo: `decided` quando nenhuma foto espera decisão;
# `suggested` quando a tag ideal dele é uma das tags sugeridas; `attention` quando o modelo pede
# atenção ou a resposta falhou; `similar` e `model` separam quem respondeu (nível 0, ou os níveis 1
# e 2, que são modelos).
ReviewSituation = Literal["similar", "model", "attention", "suggested", "decided"]
# `replace` troca as tags das fotos pelas escolhidas; `add` acrescenta e `remove` tira as
# escolhidas, o que só o modo sem o digiKam oferece.
TagMode = Literal["replace", "add", "remove"]
# A decisão sobre um grupo: aceitar a sugestão, trocar a tag pela alternativa `tag` ou aprovar sem
# tag.
Decision = Literal["accept", "alternative", "no_tag"]
# Quantas fotos de capa o grupo mostra na grade.
COVER_PHOTOS = 4

GROUP_KEY_PREFIX = "group:"
PHOTOS_PAGE_SIZE = 60
# Quantos ids uma cláusula `IN` leva por vez.
ID_CHUNK = 500


class ReviewError(Exception):
    """O pedido não vale; a mensagem é para quem usa o app."""


# --- as fotos que entram e o estado de cada uma ------------------------------------------------


def _review_is_valid() -> ColumnElement[bool]:
    """A decisão existe e foi tomada sobre a resposta de agora: mesmo conteúdo, mesmo desfecho do
    grupo e mesmas tags sugeridas."""
    return and_(
        PhotoReview.id.is_not(None),
        PhotoReview.content_hash == GroupMember.content_hash,
        PhotoReview.answer_status == ClassificationGroup.outcome,
        PhotoReview.answer_tags == GroupMember.suggested_tags,
    )


def _photo_state() -> ColumnElement[str]:
    return case((_review_is_valid(), PhotoReview.state), else_="to_review")


def _reviewable[*Columns](
    statement: Select[*Columns], *, answered_only: bool = True
) -> Select[*Columns]:
    """As fotos da revisão: as elegíveis da classificação, em grupo respondido sobre o conteúdo de
    agora. Com `answered_only` falso, o grupo que ainda espera resposta também entra."""
    answered = [ClassificationGroup.answered_at.is_not(None)] if answered_only else []
    return (
        statement.select_from(InventoryItem)
        .join(
            GroupMember,
            and_(
                GroupMember.item_id == InventoryItem.id,
                GroupMember.content_hash == InventoryItem.content_hash,
            ),
        )
        .join(
            ClassificationGroup,
            and_(
                ClassificationGroup.id == GroupMember.group_id,
                *answered,
            ),
        )
        .outerjoin(PhotoReview, PhotoReview.item_id == InventoryItem.id)
        .where(*eligible_photos())
    )


def group_key(group_id: int) -> str:
    return f"{GROUP_KEY_PREFIX}{group_id}"


def parse_group_key(key: str) -> int:
    if key.startswith(GROUP_KEY_PREFIX) and key[len(GROUP_KEY_PREFIX) :].isdecimal():
        return int(key[len(GROUP_KEY_PREFIX) :])
    raise ReviewError("Grupo desconhecido.")


def _filter_condition(photo_filter: PhotoFilter) -> ColumnElement[bool]:
    state = _photo_state()
    match photo_filter:
        case "pending":
            return state.in_(("to_review", "edited"))
        case "approved":
            return state == "approved"
        case "all":
            return true()


# --- o resumo e os grupos ----------------------------------------------------------------------


class ReviewSummary(BaseModel):
    """As fotos da revisão e o estado de cada uma."""

    # As fotos elegíveis da classificação e quantas ainda esperam resposta do modelo.
    eligible: int
    waiting: int
    # As fotos com resposta: as que a revisão mostra.
    answered: int
    to_review: int
    edited: int
    approved: int
    # Os grupos que o modelo não resolveu e as fotos deles, todas ainda a revisar.
    unresolved_groups: int
    unresolved_media: int


def summarize(session: Session) -> ReviewSummary:
    eligible = (
        session.scalar(select(func.count()).select_from(InventoryItem).where(*eligible_photos()))
        or 0
    )
    rows = session.execute(
        _reviewable(select(_photo_state().label("state"), func.count())).group_by("state")
    )
    counts = {state: count for state, count in rows}
    answered = sum(counts.values())
    unresolved = unresolved_groups(session)
    return ReviewSummary(
        eligible=eligible,
        waiting=eligible - answered,
        answered=answered,
        to_review=counts.get("to_review", 0),
        edited=counts.get("edited", 0),
        approved=counts.get("approved", 0),
        unresolved_groups=len(unresolved),
        unresolved_media=sum(group.media for group in unresolved),
    )


class UnresolvedGroup(NamedTuple):
    """Um grupo que o modelo não resolveu: o nível que o respondeu e as fotos dele."""

    id: int
    level: ClassificationLevel
    media: int


def unresolved_groups(session: Session) -> list[UnresolvedGroup]:
    """Os grupos que o modelo (nível 1 ou 2) respondeu com confiança baixa ou com "nenhuma destas"
    e em que nenhuma foto tem decisão valendo, na ordem dos ids. É o alvo de "Deixar sem tag"."""
    level = func.coalesce(ClassificationGroup.level, MODEL_LEVEL)
    rows = session.execute(
        _reviewable(
            select(ClassificationGroup.id, level, _photo_state().label("state")),
        ).where(
            level.in_((MODEL_LEVEL, HEAVY_LEVEL)),
            ClassificationGroup.outcome.in_(("tag", "new", "none_of_these")),
            or_(
                ClassificationGroup.outcome == "none_of_these",
                ClassificationGroup.confidence == "low",
            ),
        )
    )
    media: Counter[int] = Counter()
    levels: dict[int, ClassificationLevel] = {}
    decided: set[int] = set()
    for group_id, group_level, state in rows:
        media[group_id] += 1
        levels[group_id] = cast(ClassificationLevel, group_level)
        if state != "to_review":
            decided.add(group_id)
    # Uma foto com decisão valendo tira o grupo inteiro: o que ficou decidido não volta a ser
    # perguntado nem aprovado sem tag.
    return [
        UnresolvedGroup(group_id, levels[group_id], media[group_id])
        for group_id in sorted(media.keys() - decided)
    ]


def heavy_model_candidates(session: Session) -> list[UnresolvedGroup]:
    """Os grupos sem resolução que só o modelo de visão respondeu: os que o modelo maior ainda
    pode responder."""
    return [group for group in unresolved_groups(session) if group.level == MODEL_LEVEL]


class ReviewNewTag(BaseModel):
    """A tag nova que o modelo propõe: o ramo e o nome sugerido."""

    branch: str
    name: str


class ReviewCover(BaseModel):
    """Uma mídia da capa do grupo na grade."""

    item_id: int
    kind: MediaKind


class ReviewGroup(BaseModel):
    """Um grupo pelo tempo: o que o modelo respondeu sobre ele e quantas fotos estão em cada
    estado."""

    # A chave que as rotas de fotos e de ações recebem.
    key: str
    id: int
    # A hora da câmera da primeira e da última mídia; nulas na mídia sem data.
    starts_at: datetime | None
    ends_at: datetime | None
    outcome: GroupOutcome
    # Quem respondeu: 0 são as fotos parecidas, 1 é o modelo de visão.
    level: ClassificationLevel | None
    # A situação do grupo na tela.
    situation: ReviewSituation
    # A tag da lista que o grupo recebeu, em `tag`.
    tag: str | None
    # A tag nova que o modelo propõe, em `new`.
    new_tag: ReviewNewTag | None
    # A tag que o modelo daria sem lista nenhuma; nula no grupo das fotos parecidas.
    ideal_tag: str | None
    description: str | None
    failure_reason: str | None
    # O protocolo da resposta (D13): o tipo, o que falta num tipo que pede complemento e os
    # palpites dele, as outras tags que serviriam e a confiança do modelo. Nulos no grupo que
    # falhou e no que foi respondido antes do protocolo.
    kind: AnswerKind | None
    missing: str | None
    guesses: list[str]
    alternatives: list[str]
    confidence: Confidence | None
    # Por que o grupo precisa de atenção; nulo no grupo pronto para aprovar.
    attention: str | None
    # Os candidatos que foram no pedido ao modelo, cada um com o motivo.
    candidates: list[Candidate]
    # As tags novas que as fotos parecidas acrescentaram depois da resposta, cada uma com o motivo.
    added_tags: list[AddedTag]
    # As primeiras mídias do grupo em ordem de caminho, para a capa.
    covers: list[ReviewCover]
    # As fotos do grupo em cada estado.
    to_review: int
    edited: int
    approved: int

    @computed_field
    @property
    def total(self) -> int:
        return self.to_review + self.edited + self.approved


class ReviewSituationCounts(BaseModel):
    """Quantos grupos há em cada situação."""

    similar: int
    model: int
    attention: int
    suggested: int
    decided: int


class ReviewGroups(BaseModel):
    # Os grupos da situação pedida, na ordem do tempo.
    groups: list[ReviewGroup]
    counts: ReviewSituationCounts


def _state_count(name: str) -> Label[int]:
    return func.coalesce(func.sum(case((_photo_state() == name, 1), else_=0)), 0).label(name)


def _refused_keys(session: Session) -> set[str]:
    """As tags sugeridas recusadas, pelo caminho normalizado."""
    return set(session.scalars(select(RefusedTag.key)))


def _new_tag_key(branch: str | None, name: str | None) -> str:
    return normalize_tag_path(f"{branch}/{name}")


def _outcome_after_refusal(
    outcome: str | None, new_branch: str | None, new_name: str | None, refused: set[str]
) -> GroupOutcome:
    """O desfecho do grupo na tela: a tag nova que a pessoa recusou deixa o grupo sem tag."""
    if outcome == "new" and _new_tag_key(new_branch, new_name) in refused:
        return "none_of_these"
    return cast(GroupOutcome, outcome)


def _situation(group: ReviewGroup, suggested_ids: set[int]) -> ReviewSituation:
    """A situação do grupo, na ordem: decidido, com tag sugerida, com atenção, e então o nível; o
    modelo maior (nível 2) fica com o de visão em `model`."""
    if group.to_review + group.edited == 0:
        return "decided"
    if group.id in suggested_ids:
        return "suggested"
    if group.attention is not None or group.outcome == "failure":
        return "attention"
    return "similar" if group.level == 0 else "model"


def _covers(session: Session) -> dict[int, list[ReviewCover]]:
    """As primeiras `COVER_PHOTOS` mídias de cada grupo, em ordem de caminho."""
    position = (
        func.row_number()
        .over(partition_by=ClassificationGroup.id, order_by=(InventoryItem.path, InventoryItem.id))
        .label("position")
    )
    ranked = _reviewable(
        select(
            ClassificationGroup.id.label("group_id"), InventoryItem.id, InventoryItem.kind, position
        )
    ).subquery()
    rows = session.execute(
        select(ranked.c.group_id, ranked.c.id, ranked.c.kind)
        .where(ranked.c.position <= COVER_PHOTOS)
        .order_by(ranked.c.group_id, ranked.c.position)
    )
    covers: dict[int, list[ReviewCover]] = {}
    for group_id, item_id, kind in rows:
        covers.setdefault(group_id, []).append(
            ReviewCover(item_id=item_id, kind=cast(MediaKind, kind))
        )
    return covers


def _load_groups(session: Session) -> list[ReviewGroup]:
    """Todos os grupos respondidos na ordem do tempo, o sem data por último; a situação de cada um
    sai em `list_groups`."""
    refused = _refused_keys(session)
    covers = _covers(session)
    rows = session.execute(
        _reviewable(
            select(
                ClassificationGroup,
                _state_count("to_review"),
                _state_count("edited"),
                _state_count("approved"),
            )
        ).group_by(ClassificationGroup.id)
    ).all()
    found: list[ReviewGroup] = []
    for group, to_review, edited, approved in rows:
        outcome = _outcome_after_refusal(group.outcome, group.new_branch, group.new_name, refused)
        found.append(
            ReviewGroup(
                key=group_key(group.id),
                id=group.id,
                starts_at=group.starts_at,
                ends_at=group.ends_at,
                outcome=outcome,
                level=cast(ClassificationLevel | None, group.level),
                situation="model",
                tag=group.tag,
                new_tag=(
                    None
                    if outcome != "new"
                    else ReviewNewTag(
                        branch=cast(str, group.new_branch), name=cast(str, group.new_name)
                    )
                ),
                ideal_tag=group.ideal_tag,
                description=group.description,
                failure_reason=group.failure_reason,
                kind=cast(AnswerKind | None, group.kind),
                missing=group.missing,
                guesses=group.guesses or [],
                alternatives=group.alternatives or [],
                confidence=cast(Confidence | None, group.confidence),
                attention=group.attention,
                candidates=[Candidate.model_validate(entry) for entry in group.candidates or []],
                added_tags=[AddedTag.model_validate(entry) for entry in group.added_tags or []],
                covers=covers.get(group.id, []),
                to_review=to_review,
                edited=edited,
                approved=approved,
            )
        )
    found.sort(key=lambda g: (g.starts_at is None, g.starts_at or datetime.min, g.id))
    return found


def list_groups(
    session: Session, situation: ReviewSituation, known_tags: Iterable[str] | None
) -> ReviewGroups:
    """Os grupos da `situation` na ordem do tempo, com a contagem de grupos de cada situação.
    `known_tags` é a árvore do digiKam, que decide quais grupos pedem uma tag sugerida; sem ela
    (`None`), nenhum grupo está em `suggested`."""
    groups = _load_groups(session)
    suggested_ids: set[int] = set()
    if known_tags is not None:
        suggestions = _ask_suggestions(session, groups, known_tags)
        suggested_ids = {
            group_id
            for suggestion in [*suggestions.shared, *suggestions.single]
            for group_id in suggestion.group_ids
        }
    for group in groups:
        group.situation = _situation(group, suggested_ids)
    counts = Counter(group.situation for group in groups)
    return ReviewGroups(
        groups=[group for group in groups if group.situation == situation],
        counts=ReviewSituationCounts(
            similar=counts["similar"],
            model=counts["model"],
            attention=counts["attention"],
            suggested=counts["suggested"],
            decided=counts["decided"],
        ),
    )


# --- as fotos de um grupo ----------------------------------------------------------------------


class ReviewPhoto(BaseModel):
    item_id: int
    # O caminho a partir da pasta de entrada; fora dela, o caminho inteiro.
    relative_path: str
    kind: MediaKind
    # A duração do vídeo; vazia na foto.
    duration_seconds: float | None
    state: PhotoState
    # O desfecho do grupo da foto.
    status: GroupOutcome
    failure_reason: str | None
    # A tag do que a foto mostra, quando ela destoa do grupo.
    content_tag: str | None
    # As tags que o modelo dá à foto: a do grupo e a de conteúdo.
    suggested_tags: list[str]
    # As tags que a foto leva agora: a sugestão, ou as da decisão.
    tags: list[str]


class ReviewPhotoPage(BaseModel):
    items: list[ReviewPhoto]
    # Quantas fotos o grupo tem no recorte, contando as de outras páginas.
    total: int


def list_photos(
    session: Session,
    group_key_value: str,
    photo_filter: PhotoFilter,
    inbox: str,
    *,
    offset: int,
    limit: int,
) -> ReviewPhotoPage:
    conditions = [
        ClassificationGroup.id == parse_group_key(group_key_value),
        _filter_condition(photo_filter),
    ]
    total = session.scalar(_reviewable(select(func.count())).where(*conditions)) or 0
    refused = _refused_keys(session)
    rows = session.execute(
        _reviewable(
            select(
                InventoryItem.id,
                InventoryItem.path,
                InventoryItem.kind,
                InventoryItem.duration_seconds,
                ClassificationGroup.outcome,
                ClassificationGroup.new_branch,
                ClassificationGroup.new_name,
                ClassificationGroup.failure_reason,
                GroupMember.content_tag,
                GroupMember.suggested_tags,
                _photo_state().label("state"),
                PhotoReview.tags,
            )
        )
        .where(*conditions)
        .order_by(InventoryItem.path, InventoryItem.id)
        .offset(offset)
        .limit(limit)
    )
    items = [
        ReviewPhoto(
            item_id=item_id,
            relative_path=relative_to_inbox(path, inbox),
            kind=cast(MediaKind, kind),
            duration_seconds=duration_seconds,
            state=cast(PhotoState, state),
            status=_outcome_after_refusal(outcome, new_branch, new_name, refused),
            failure_reason=failure_reason,
            content_tag=content_tag,
            suggested_tags=suggested,
            tags=suggested if state == "to_review" else review_tags,
        )
        for (
            item_id,
            path,
            kind,
            duration_seconds,
            outcome,
            new_branch,
            new_name,
            failure_reason,
            content_tag,
            suggested,
            state,
            review_tags,
        ) in rows
    ]
    return ReviewPhotoPage(items=items, total=total)


# --- as ações sobre fotos ----------------------------------------------------------------------


class ReviewTarget(BaseModel):
    """Em quais fotos a ação vale: as `item_ids` escolhidas ou o grupo inteiro no recorte."""

    group: str | None = None
    filter: PhotoFilter = "pending"
    item_ids: list[int] | None = None

    @model_validator(mode="after")
    def exactly_one_scope(self) -> Self:
        if (self.group is None) == (self.item_ids is None):
            raise ValueError("Informe o grupo ou as fotos, só um dos dois.")
        return self


class ReviewActionResult(BaseModel):
    # As fotos que mudaram de estado ou de tags.
    changed: int
    # As fotos que a ação deixou como estavam por já estarem aprovadas: ela só vale depois de
    # voltarem a revisar.
    skipped: int


class LevelZeroResult(ReviewActionResult):
    """O resultado de uma ação que mexe no índice das fotos parecidas, com as tags cujo nível 0 a
    rota entrega à fila depois de fechar a sessão. Essas tags não vão para a resposta da API."""

    level_zero_tags: list[str] = Field(default_factory=list, exclude=True)


class ReviewPhotoDraft(BaseModel):
    """O rascunho de uma foto: as tags que ela levava e o estado em que estava."""

    item_id: int
    tags: list[str]
    state: PhotoState


class ReviewTagsResult(ReviewActionResult):
    # O rascunho de antes de cada foto que mudou, o que a restauração devolve.
    previous: list[ReviewPhotoDraft]


@dataclass
class _Photo:
    item_id: int
    content_hash: str
    status: str
    suggested_tags: list[str]
    # O ramo e o nome da tag nova do grupo, quando o desfecho dele é `new`.
    new_branch: str | None
    new_name: str | None
    # A tag que o modelo deu ao grupo e o tipo da resposta dele.
    group_tag: str | None
    kind: str | None
    # As alternativas do modelo: a tag trocada por uma delas segue trocável por outra.
    alternatives: list[str] | None
    review: PhotoReview | None
    state: PhotoState
    # A pessoa recusou a tag nova do grupo: a foto fica sem ela.
    new_tag_refused: bool = False

    @property
    def tags(self) -> list[str]:
        if self.review is None or self.state == "to_review":
            return list(self.suggested_tags)
        return list(self.review.tags)


def _load_photos(session: Session, target: ReviewTarget) -> list[_Photo]:
    if target.item_ids is not None:
        conditions = [InventoryItem.id.in_(target.item_ids)]
    else:
        conditions = [
            ClassificationGroup.id == parse_group_key(cast(str, target.group)),
            _filter_condition(target.filter),
        ]
    rows = session.execute(
        _reviewable(
            select(
                InventoryItem.id,
                GroupMember.content_hash,
                ClassificationGroup.outcome,
                GroupMember.suggested_tags,
                ClassificationGroup.new_branch,
                ClassificationGroup.new_name,
                ClassificationGroup.tag,
                ClassificationGroup.kind,
                ClassificationGroup.alternatives,
                PhotoReview,
                _photo_state().label("state"),
            )
        )
        .where(*conditions)
        .order_by(InventoryItem.path)
    )
    photos = [_Photo(*row) for row in rows]
    refused = _refused_keys(session)
    for photo in photos:
        photo.new_tag_refused = photo.status == "new" and (
            _new_tag_key(photo.new_branch, photo.new_name) in refused
        )
    return photos


def _write(session: Session, photo: _Photo, state: PhotoState, tags: list[str]) -> None:
    """Grava a decisão com a marca da resposta de agora."""
    review = photo.review
    if review is None:
        review = PhotoReview(item_id=photo.item_id)
        session.add(review)
        photo.review = review
    review.state = state
    review.tags = tags
    review.content_hash = photo.content_hash
    review.answer_status = photo.status
    review.answer_tags = list(photo.suggested_tags)
    photo.state = state


def sync_index(session: Session, item_ids: Sequence[int]) -> None:
    """Deixa o índice de fotos parecidas como a revisão está: a foto aprovada entra com as tags
    dela, e a que não está aprovada sai. Só o aprovado é referência."""
    approved: dict[int, list[str]] = {}
    for start in range(0, len(item_ids), ID_CHUNK):
        rows = session.execute(
            _reviewable(select(InventoryItem.id, PhotoReview.tags)).where(
                InventoryItem.id.in_(item_ids[start : start + ID_CHUNK]),
                _photo_state() == "approved",
            )
        )
        approved.update({item_id: tags for item_id, tags in rows})
    learning.learn(session, approved, set(item_ids) - set(approved))
    session.commit()


def unreviewed_group_ids(session: Session) -> list[int]:
    """Os grupos em que nenhuma mídia elegível tem decisão valendo, respondidos ou não: a decisão
    vencida não conta."""
    rows = session.execute(
        _reviewable(
            select(ClassificationGroup.id, _photo_state().label("state")), answered_only=False
        )
    )
    decided: set[int] = set()
    seen: set[int] = set()
    for group_id, state in rows:
        seen.add(group_id)
        if state != "to_review":
            decided.add(group_id)
    return sorted(seen - decided)


def sync_index_at(database: StateDatabase, path: str) -> None:
    """A mídia que voltou para a entrada em `path` volta ao índice quando continua aprovada."""
    with database.session() as session:
        item_ids = list(session.scalars(select(InventoryItem.id).where(InventoryItem.path == path)))
        sync_index(session, item_ids)


class ApprovedMedia(NamedTuple):
    """Uma foto aprovada: a data e as tags finais."""

    taken_at: datetime | None
    tags: tuple[str, ...]


def approved_media(session: Session) -> list[ApprovedMedia]:
    """As fotos aprovadas da entrada: o calendário as conta como as da Biblioteca."""
    rows = session.execute(
        _reviewable(select(InventoryItem.taken_at, PhotoReview.tags)).where(
            _photo_state() == "approved"
        )
    )
    return [ApprovedMedia(taken_at, tuple(tags)) for taken_at, tags in rows]


def _tags_added_by_similar_photos(session: Session) -> dict[str, str]:
    """As tags que algum grupo recebeu das fotos parecidas, pelo caminho normalizado."""
    added = session.scalars(
        select(ClassificationGroup.added_tags).where(ClassificationGroup.added_tags.is_not(None))
    )
    return {
        normalize_tag_path(entry["tag"]): entry["tag"]
        for entries in added
        for entry in entries or []
    }


def revert(session: Session, target: ReviewTarget) -> LevelZeroResult:
    """A foto volta a "a revisar": a decisão sai e a sugestão do modelo vale de novo. As tags que a
    foto tinha aprovadas e que algum grupo recebeu das fotos parecidas pedem o nível 0 de novo."""
    changed = 0
    photos = _load_photos(session, target)
    approved_tags: set[str] = set()
    for photo in photos:
        if photo.review is None:
            continue
        if photo.state == "approved":
            approved_tags.update(normalize_tag_path(tag) for tag in photo.review.tags)
        changed += photo.state != "to_review"
        session.delete(photo.review)
    added = _tags_added_by_similar_photos(session)
    session.commit()
    sync_index(session, [photo.item_id for photo in photos])
    return LevelZeroResult(
        changed=changed,
        skipped=0,
        level_zero_tags=[added[key] for key in sorted(approved_tags & added.keys())],
    )


def _changed_tags(current: list[str], tags: list[str], mode: TagMode) -> list[str]:
    if mode == "add":
        return list(dict.fromkeys([*current, *tags]))
    if mode == "remove":
        return [tag for tag in current if tag not in tags]
    return list(dict.fromkeys(tags))


def change_tags(
    session: Session, target: ReviewTarget, tags: list[str], mode: TagMode = "replace"
) -> ReviewTagsResult:
    """Troca as tags das fotos pelas `tags` (ou, em `add` e `remove`, acrescenta ou tira as `tags`
    das que cada foto já tem): a foto cujas tags mudam fica editada. O resultado leva o rascunho de
    antes de cada foto que mudou."""
    changed = 0
    previous: list[ReviewPhotoDraft] = []
    photos = _load_photos(session, target)
    for photo in photos:
        new_tags = _changed_tags(photo.tags, tags, mode)
        if new_tags != photo.tags:
            previous.append(
                ReviewPhotoDraft(item_id=photo.item_id, tags=photo.tags, state=photo.state)
            )
            _write(session, photo, "edited", new_tags)
            changed += 1
    session.commit()
    sync_index(session, [photo.item_id for photo in photos])
    return ReviewTagsResult(changed=changed, skipped=0, previous=previous)


def restore_tags(session: Session, previous: list[ReviewPhotoDraft]) -> ReviewActionResult:
    """Devolve cada foto ao rascunho e ao estado de antes da troca. A foto que não está mais
    editada (aprovada ou voltada à revisão depois da troca) fica como está e conta em `skipped`."""
    drafts = {draft.item_id: draft for draft in previous}
    changed = 0
    photos = _load_photos(session, ReviewTarget(item_ids=list(drafts)))
    for photo in photos:
        draft = drafts[photo.item_id]
        if photo.state != "edited" or photo.review is None:
            continue
        if draft.state == "to_review":
            session.delete(photo.review)
        else:
            _write(session, photo, draft.state, draft.tags)
        changed += 1
    session.commit()
    sync_index(session, [photo.item_id for photo in photos])
    return ReviewActionResult(changed=changed, skipped=len(drafts) - changed)


# --- as tags sugeridas ----------------------------------------------------------------------------

# A tag ideal que o digiKam ainda não tem e que este tanto de grupos pede vira uma sugestão no topo
# da tela; com menos grupos, ela aparece no cartão do grupo.
SHARED_SUGGESTION_GROUPS = 2

SuggestionDecision = Literal["create", "rename", "refuse"]


class SuggestedTag(BaseModel):
    """Uma tag ideal que o digiKam não tem, pedida por um ou mais grupos a revisar."""

    # O caminho normalizado: a identidade da sugestão e o que a recusa guarda.
    key: str
    # O caminho na grafia mais pedida entre os grupos.
    name: str
    groups: int
    # As fotos a revisar desses grupos.
    media: int
    group_ids: list[int]


class SuggestedTags(BaseModel):
    # As pedidas por 2 ou mais grupos, para a lista do topo.
    shared: list[SuggestedTag]
    # As pedidas por um grupo só, para o cartão dele.
    single: list[SuggestedTag]


def _most_asked_spelling(groups: Sequence[ReviewGroup]) -> str:
    """A grafia da tag ideal que mais grupos deram; no empate, a do grupo mais antigo."""
    counts = Counter(cast(str, group.ideal_tag) for group in groups)
    oldest = {
        spelling: min(group.id for group in groups if group.ideal_tag == spelling)
        for spelling in counts
    }
    return min(counts, key=lambda spelling: (-counts[spelling], oldest[spelling]))


def _by_media(suggestion: SuggestedTag) -> tuple[int, str]:
    return (-suggestion.media, suggestion.name)


def suggested_tags(session: Session, known_tags: Iterable[str]) -> SuggestedTags:
    return _ask_suggestions(session, _load_groups(session), known_tags)


def _ask_suggestions(
    session: Session, groups: Sequence[ReviewGroup], known_tags: Iterable[str]
) -> SuggestedTags:
    """As tags ideais dos grupos a revisar que o digiKam (`known_tags`, a árvore inteira) não tem e
    a pessoa não recusou, agrupadas pelo caminho normalizado. Só o grupo respondido pelo modelo
    pede tag ideal. O grupo de tag nova pedida por ele só entra na lista do topo: o cartão dele já
    mostra a tag nova."""
    known = tag_index(known_tags)
    refused = _refused_keys(session)
    asked: dict[str, list[ReviewGroup]] = {}
    for group in groups:
        if group.to_review + group.edited == 0 or group.level == 0 or group.ideal_tag is None:
            continue
        key = normalize_tag_path(group.ideal_tag)
        if key not in known and key not in refused:
            asked.setdefault(key, []).append(group)

    shared: list[SuggestedTag] = []
    single: list[SuggestedTag] = []
    for key, groups in asked.items():
        suggestion = SuggestedTag(
            key=key,
            name=_most_asked_spelling(groups),
            groups=len(groups),
            media=sum(group.to_review + group.edited for group in groups),
            group_ids=sorted(group.id for group in groups),
        )
        if len(groups) >= SHARED_SUGGESTION_GROUPS:
            shared.append(suggestion)
        elif groups[0].outcome != "new":
            single.append(suggestion)
    return SuggestedTags(shared=sorted(shared, key=_by_media), single=sorted(single, key=_by_media))


def decide_suggested_tag(
    session: Session,
    known_tags: Sequence[str],
    key: str,
    decision: SuggestionDecision,
    new_name: str | None = None,
) -> LevelZeroResult:
    """Decide por todos os grupos que pediram a tag sugerida `key`. `create` e `rename` acrescentam
    o caminho (o sugerido, ou `new_name`) às fotos a revisar e editadas desses grupos, junto das
    tags que cada uma já leva, e as aprovam; `refuse` guarda o nome e deixa cada grupo com a
    escolha do modelo. A tag que o digiKam não tem pede o nível 0 de novo nos grupos dela."""
    suggestions = suggested_tags(session, known_tags)
    found = next(
        (item for item in [*suggestions.shared, *suggestions.single] if item.key == key), None
    )
    if found is None:
        raise ReviewError("Essa tag sugerida não vale mais: a lista mudou.")
    if decision == "refuse":
        session.add(RefusedTag(key=key))
        session.commit()
        return LevelZeroResult(changed=found.media, skipped=0)

    path = found.name
    if decision == "rename":
        path = clean_tag_path(new_name or "")
        if path is None:
            raise ReviewError(
                "O caminho da tag precisa ter ao menos dois níveis, "
                f"cada um de 1 a {MAX_NEW_TAG_NAME_LENGTH} caracteres."
            )
    # A tag que o digiKam já tem entra com o caminho real dele.
    existing = find_tag(path, known_tags)
    path = existing or path
    changed = 0
    photos: list[_Photo] = []
    for group_id in found.group_ids:
        photos.extend(_load_photos(session, ReviewTarget(group=group_key(group_id))))
    for photo in photos:
        if photo.state in ("to_review", "edited"):
            _write(session, photo, "approved", list(dict.fromkeys([*photo.tags, path])))
            changed += 1
    session.commit()
    sync_index(session, [photo.item_id for photo in photos])
    return LevelZeroResult(
        changed=changed, skipped=0, level_zero_tags=[] if existing or not changed else [path]
    )


# --- a aprovação -------------------------------------------------------------------------------


def _new_tag_name(name: str | None) -> str:
    """O nome do filho novo: de 1 a 60 caracteres e nenhuma barra."""
    name = (name or "").strip()
    if not name or "/" in name or len(name) > MAX_NEW_TAG_NAME_LENGTH:
        raise ReviewError(
            f'O nome da tag nova precisa ter de 1 a {MAX_NEW_TAG_NAME_LENGTH} caracteres, sem "/".'
        )
    return name


def _swap_group_tag(photo: _Photo, tag: str) -> list[str]:
    """As tags da foto com a tag do grupo (ou a alternativa que já a substituiu) trocada por `tag`,
    na mesma posição; sem tag do grupo entre elas, `tag` entra na frente."""
    current = photo.tags
    replaced = next(
        (known for known in [photo.group_tag, *(photo.alternatives or [])] if known in current),
        None,
    )
    if replaced is not None:
        swapped = [tag if existing == replaced else existing for existing in current]
    else:
        swapped = [tag, *current]
    return list(dict.fromkeys(swapped))


def decide(
    session: Session,
    target: ReviewTarget,
    decision: Decision,
    *,
    tag: str | None = None,
    new_tag_name: str | None = None,
) -> LevelZeroResult:
    """Aprova as fotos a revisar e as editadas; a já aprovada segue como está e conta em `skipped`.

    - `accept`: cada foto leva as tags que tem agora. A foto a revisar de um grupo com tag nova
      recebe também essa tag, com o ramo do modelo e o nome `new_tag_name`, que a ação então exige.
      A foto a revisar de um grupo que pede complemento troca o tipo pelo filho de nome
      `new_tag_name`, quando o nome vem; sem nome, leva o tipo. A tag nova aprovada pede o nível 0
      de novo nos grupos dela.
    - `alternative`: a tag do grupo vira `tag`, que precisa ser uma das alternativas do modelo para
      o grupo da foto.
    - `no_tag`: a foto fica aprovada sem tag nenhuma.
    """
    photos = _load_photos(session, target)
    open_photos = [photo for photo in photos if photo.state != "approved"]

    def takes_new_tag(photo: _Photo) -> bool:
        return photo.state == "to_review" and photo.status == "new" and not photo.new_tag_refused

    def takes_complement(photo: _Photo) -> bool:
        return (
            photo.state == "to_review"
            and photo.kind == KIND_COMPLEMENT
            and photo.group_tag is not None
        )

    name = complement = None
    if decision == "accept":
        if any(takes_new_tag(photo) for photo in open_photos):
            name = _new_tag_name(new_tag_name)
        if (new_tag_name or "").strip() and any(takes_complement(photo) for photo in open_photos):
            complement = _new_tag_name(new_tag_name)
    if decision == "alternative" and (
        tag is None or any(tag not in (photo.alternatives or []) for photo in open_photos)
    ):
        raise ReviewError("Essa tag não está entre as alternativas do modelo para o grupo.")

    new_tags: dict[str, str] = {}
    for photo in open_photos:
        match decision:
            case "no_tag":
                tags: list[str] = []
            case "alternative":
                tags = _swap_group_tag(photo, cast(str, tag))
            case "accept":
                tags = photo.tags
                if takes_new_tag(photo):
                    new_tag = f"{photo.new_branch}/{name}"
                    new_tags.setdefault(normalize_tag_path(new_tag), new_tag)
                    tags = list(dict.fromkeys([*tags, new_tag]))
                elif complement is not None and takes_complement(photo):
                    child = f"{photo.group_tag}/{complement}"
                    tags = list(
                        dict.fromkeys(
                            [
                                child if existing == photo.group_tag else existing
                                for existing in tags
                            ]
                        )
                    )
        _write(session, photo, "approved", tags)
    session.commit()
    sync_index(session, [photo.item_id for photo in photos])
    return LevelZeroResult(
        changed=len(open_photos),
        skipped=len(photos) - len(open_photos),
        level_zero_tags=list(new_tags.values()),
    )


class UntaggedResult(ReviewActionResult):
    """O que "Deixar sem tag" fez: os grupos que mudaram, com a chave de cada um para desfazer."""

    groups: int
    group_keys: list[str]


def leave_unresolved_untagged(session: Session) -> UntaggedResult:
    """Aprova sem tag as fotos a revisar dos grupos que o modelo não resolveu. Cada grupo é uma
    decisão `no_tag`, e desfazer é reverter as mesmas chaves."""
    changed = skipped = 0
    keys: list[str] = []
    for group in unresolved_groups(session):
        key = group_key(group.id)
        result = decide(session, ReviewTarget(group=key), "no_tag")
        changed += result.changed
        skipped += result.skipped
        if result.changed:
            keys.append(key)
    return UntaggedResult(changed=changed, skipped=skipped, groups=len(keys), group_keys=keys)


# --- as tags finais, para a gravação dos sidecars ----------------------------------------------


@dataclass(frozen=True)
class ApprovedPhoto:
    item_id: int
    path: str
    # As tags da foto; vazia quando a foto foi aprovada sem tag.
    tags: tuple[str, ...]


def approved_photos(session: Session) -> list[ApprovedPhoto]:
    """Para cada foto aprovada, a lista final de caminhos de tag, em ordem de caminho."""
    rows = session.execute(
        _reviewable(select(InventoryItem.id, InventoryItem.path, PhotoReview.tags))
        .where(_photo_state() == "approved")
        .order_by(InventoryItem.path, InventoryItem.id)
    )
    return [
        ApprovedPhoto(item_id=item_id, path=path, tags=tuple(tags)) for item_id, path, tags in rows
    ]
