"""A revisão: quem entra, os grupos da tela, as ações sobre fotos e eventos e as tags finais que a
gravação dos sidecars lê."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal, Self, cast

from pydantic import BaseModel, computed_field, model_validator
from sqlalchemy import ColumnElement, Label, Select, and_, case, delete, func, select
from sqlalchemy.orm import Session

from ..classification.batch import eligible_photos
from ..classification.models import (
    ClassificationResult,
    Event,
    EventMember,
    EventStatus,
    ResultStatus,
)
from ..inventory.models import InventoryItem
from ..inventory.service import relative_to_inbox
from ..llm import MAX_EVENT_NAME_LENGTH
from ..state import StateDatabase
from .models import EventReview, EventReviewState, PhotoReview

# O estado de uma foto na tela: o gravado (`edited`, `approved`, `rejected`) ou `to_review`, sem
# decisão ou com a decisão vencida.
PhotoState = Literal["to_review", "edited", "approved", "rejected"]
# O recorte da tela: "A revisar" junta `to_review` e `edited`.
ReviewFilter = Literal["pending", "approved", "rejected"]
GroupKind = Literal["event", "tag", "none_of_these", "failure"]
EventAction = Literal["approve_suggestion", "set_type", "no_event", "revert"]
TagMode = Literal["replace", "add", "remove"]

EVENT_KEY_PREFIX = "event:"
TAG_KEY_PREFIX = "tag:"
NONE_OF_THESE_KEY = "none_of_these"
FAILURE_KEY = "failure"
PHOTOS_PAGE_SIZE = 60


class ReviewError(Exception):
    """O pedido não vale; a mensagem é para quem usa o app."""


# --- as fotos que entram e o estado de cada uma ------------------------------------------------


def _review_is_valid() -> ColumnElement[bool]:
    """A decisão existe e foi tomada sobre a resposta de agora: mesmo conteúdo, mesmo status e
    mesmas tags sugeridas."""
    return and_(
        PhotoReview.id.is_not(None),
        PhotoReview.content_hash == ClassificationResult.content_hash,
        PhotoReview.answer_status == ClassificationResult.status,
        PhotoReview.answer_tags == ClassificationResult.suggested_tags,
    )


def _photo_state() -> ColumnElement[str]:
    return case((_review_is_valid(), PhotoReview.state), else_="to_review")


def _reviewable[*Columns](statement: Select[*Columns]) -> Select[*Columns]:
    """As fotos da revisão: as elegíveis da classificação com resposta do conteúdo de agora."""
    return (
        statement.select_from(InventoryItem)
        .join(
            ClassificationResult,
            and_(
                ClassificationResult.item_id == InventoryItem.id,
                ClassificationResult.content_hash == InventoryItem.content_hash,
            ),
        )
        .outerjoin(EventMember, EventMember.item_id == InventoryItem.id)
        .outerjoin(PhotoReview, PhotoReview.item_id == InventoryItem.id)
        .where(*eligible_photos())
    )


def _first_tag() -> ColumnElement[str]:
    return func.json_extract(ClassificationResult.suggested_tags, "$[0]")


@dataclass(frozen=True)
class GroupRef:
    kind: GroupKind
    # O id do evento ou o caminho da tag; nulo nos outros grupos.
    ref: str | None = None

    @property
    def key(self) -> str:
        match self.kind:
            case "event":
                return f"{EVENT_KEY_PREFIX}{self.ref}"
            case "tag":
                return f"{TAG_KEY_PREFIX}{self.ref}"
            case "none_of_these":
                return NONE_OF_THESE_KEY
            case "failure":
                return FAILURE_KEY


def parse_group_key(key: str) -> GroupRef:
    if key == NONE_OF_THESE_KEY:
        return GroupRef("none_of_these")
    if key == FAILURE_KEY:
        return GroupRef("failure")
    if key.startswith(EVENT_KEY_PREFIX) and key[len(EVENT_KEY_PREFIX) :].isdecimal():
        return GroupRef("event", key[len(EVENT_KEY_PREFIX) :])
    if key.startswith(TAG_KEY_PREFIX) and len(key) > len(TAG_KEY_PREFIX):
        return GroupRef("tag", key[len(TAG_KEY_PREFIX) :])
    raise ReviewError("Grupo desconhecido.")


def _group_conditions(group: GroupRef) -> list[ColumnElement[bool]]:
    """Quem pertence ao grupo: a foto de evento vai para o evento, as demais pela resposta."""
    if group.kind == "event":
        return [EventMember.event_id == int(cast(str, group.ref))]
    outside_events = EventMember.event_id.is_(None)
    match group.kind:
        case "tag":
            return [
                outside_events,
                ClassificationResult.status == "suggestion",
                _first_tag() == group.ref,
            ]
        case "none_of_these":
            return [outside_events, ClassificationResult.status == "none_of_these"]
        case _:
            return [outside_events, ClassificationResult.status == "failure"]


def _filter_condition(review_filter: ReviewFilter) -> ColumnElement[bool]:
    state = _photo_state()
    if review_filter == "pending":
        return state.in_(("to_review", "edited"))
    return state == review_filter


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
    rejected: int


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
    return ReviewSummary(
        eligible=eligible,
        waiting=eligible - answered,
        answered=answered,
        to_review=counts.get("to_review", 0),
        edited=counts.get("edited", 0),
        approved=counts.get("approved", 0),
        rejected=counts.get("rejected", 0),
    )


class ReviewEventDecision(BaseModel):
    state: EventReviewState
    # O caminho completo da tag do evento; nulo em "sem evento".
    tag_path: str | None
    # A tag ainda não existe na árvore do digiKam.
    is_new: bool


class ReviewEvent(BaseModel):
    """O cabeçalho do grupo de um evento: o período, o que o modelo respondeu e a decisão."""

    id: int
    starts_at: datetime
    ends_at: datetime
    photo_count: int
    # Nulo enquanto o modelo não respondeu.
    status: EventStatus | None
    event_type: str | None
    is_new: bool
    suggested_name: str | None
    failure_reason: str | None
    # Nulo com o evento a revisar.
    decision: ReviewEventDecision | None


class ReviewGroup(BaseModel):
    # A chave que as rotas de fotos e de ações recebem.
    key: str
    kind: GroupKind
    # O caminho da primeira tag sugerida, nos grupos de tag.
    tag: str | None
    # As fotos do grupo em cada estado.
    to_review: int
    edited: int
    approved: int
    rejected: int
    event: ReviewEvent | None

    @computed_field
    @property
    def total(self) -> int:
        return self.to_review + self.edited + self.approved + self.rejected


class ReviewGroups(BaseModel):
    groups: list[ReviewGroup]


def _valid_event_decision(event: Event, review: EventReview | None) -> EventReview | None:
    """A decisão do evento vale com a assinatura e a resposta do modelo de agora."""
    if review is None or review.signature != event.signature:
        return None
    same_answer = (
        review.answer_status == event.status
        and review.answer_event_type == event.event_type
        and review.answer_suggested_name == event.suggested_name
    )
    return review if same_answer else None


def _review_event(event: Event, review: EventReview | None) -> ReviewEvent:
    decision = _valid_event_decision(event, review)
    return ReviewEvent(
        id=event.id,
        starts_at=event.starts_at,
        ends_at=event.ends_at,
        photo_count=event.photo_count,
        status=cast(EventStatus | None, event.status),
        event_type=event.event_type,
        is_new=event.is_new,
        suggested_name=event.suggested_name,
        failure_reason=event.failure_reason,
        decision=None
        if decision is None
        else ReviewEventDecision(
            state=cast(EventReviewState, decision.state),
            tag_path=decision.tag_path,
            is_new=decision.is_new,
        ),
    )


def event_header(session: Session, event: Event) -> ReviewEvent:
    review = session.scalar(select(EventReview).where(EventReview.signature == event.signature))
    return _review_event(event, review)


def _state_count(name: str) -> Label[int]:
    return func.coalesce(func.sum(case((_photo_state() == name, 1), else_=0)), 0).label(name)


def _group_matches(group: ReviewGroup, review_filter: ReviewFilter) -> bool:
    """O grupo aparece no recorte quando tem foto nele ou, num evento, a decisão do evento cabe
    nele."""
    decision = None if group.event is None else group.event.decision
    match review_filter:
        case "pending":
            event_pending = group.event is not None and decision is None
            return group.to_review + group.edited > 0 or event_pending
        case "approved":
            return group.approved > 0 or decision is not None
        case "rejected":
            return group.rejected > 0


def list_groups(session: Session, review_filter: ReviewFilter) -> ReviewGroups:
    """Os grupos na ordem da tela: eventos pelo tempo, a primeira tag sugerida pelo caminho,
    "nenhuma destas" e as falhas."""
    outside_events = EventMember.event_id.is_(None)
    group_status = case((outside_events, ClassificationResult.status)).label("group_status")
    group_tag = case(
        (and_(outside_events, ClassificationResult.status == "suggestion"), _first_tag())
    ).label("group_tag")
    rows = session.execute(
        _reviewable(
            select(
                EventMember.event_id,
                group_status,
                group_tag,
                _state_count("to_review"),
                _state_count("edited"),
                _state_count("approved"),
                _state_count("rejected"),
            )
        ).group_by(EventMember.event_id, "group_status", "group_tag")
    ).all()

    event_ids = [row.event_id for row in rows if row.event_id is not None]
    events = {
        event.id: event for event in session.scalars(select(Event).where(Event.id.in_(event_ids)))
    }
    reviews = {
        review.signature: review
        for review in session.scalars(
            select(EventReview).where(
                EventReview.signature.in_([e.signature for e in events.values()])
            )
        )
    }

    groups: list[tuple[tuple[int, Any, str], ReviewGroup]] = []
    for row in rows:
        counts = {
            "to_review": row.to_review,
            "edited": row.edited,
            "approved": row.approved,
            "rejected": row.rejected,
        }
        if row.event_id is not None:
            event = events[row.event_id]
            ref = GroupRef("event", str(event.id))
            order = (0, event.starts_at, f"{event.id:012d}")
            group = ReviewGroup(
                key=ref.key,
                kind="event",
                tag=None,
                event=_review_event(event, reviews.get(event.signature)),
                **counts,
            )
        elif row.group_status == "suggestion":
            ref = GroupRef("tag", row.group_tag)
            order = (1, "", row.group_tag)
            group = ReviewGroup(key=ref.key, kind="tag", tag=row.group_tag, event=None, **counts)
        else:
            kind = cast(GroupKind, row.group_status)
            ref = GroupRef(kind)
            order = (2 if kind == "none_of_these" else 3, "", "")
            group = ReviewGroup(key=ref.key, kind=kind, tag=None, event=None, **counts)
        if _group_matches(group, review_filter):
            groups.append((order, group))
    groups.sort(key=lambda entry: entry[0])
    return ReviewGroups(groups=[group for _, group in groups])


# --- as fotos de um grupo ----------------------------------------------------------------------


class ReviewPhoto(BaseModel):
    item_id: int
    # O caminho a partir da pasta de entrada; fora dela, o caminho inteiro.
    relative_path: str
    state: PhotoState
    # O que o modelo respondeu para a foto.
    status: ResultStatus
    failure_reason: str | None
    suggested_tags: list[str]
    # As tags que a foto leva agora: a sugestão, ou as da decisão.
    tags: list[str]


class ReviewPhotoPage(BaseModel):
    items: list[ReviewPhoto]
    # Quantas fotos o grupo tem no recorte, contando as de outras páginas.
    total: int


def list_photos(
    session: Session,
    group_key: str,
    review_filter: ReviewFilter,
    inbox: str,
    *,
    offset: int,
    limit: int,
) -> ReviewPhotoPage:
    conditions = [*_group_conditions(parse_group_key(group_key)), _filter_condition(review_filter)]
    total = session.scalar(_reviewable(select(func.count())).where(*conditions)) or 0
    rows = session.execute(
        _reviewable(
            select(
                InventoryItem.id,
                InventoryItem.path,
                ClassificationResult.status,
                ClassificationResult.failure_reason,
                ClassificationResult.suggested_tags,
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
            state=cast(PhotoState, state),
            status=cast(ResultStatus, status),
            failure_reason=failure_reason,
            suggested_tags=suggested,
            tags=suggested if state == "to_review" else review_tags,
        )
        for item_id, path, status, failure_reason, suggested, state, review_tags in rows
    ]
    return ReviewPhotoPage(items=items, total=total)


# --- as ações sobre fotos ----------------------------------------------------------------------


class ReviewTarget(BaseModel):
    """Em quais fotos a ação vale: as `item_ids` escolhidas ou o grupo inteiro no recorte."""

    group: str | None = None
    filter: ReviewFilter = "pending"
    item_ids: list[int] | None = None

    @model_validator(mode="after")
    def exactly_one_scope(self) -> Self:
        if (self.group is None) == (self.item_ids is None):
            raise ValueError("Informe o grupo ou as fotos, só um dos dois.")
        return self


class ReviewActionResult(BaseModel):
    # As fotos que mudaram de estado ou de tags.
    changed: int
    # As fotos rejeitadas que a ação deixou como estavam: ela só vale depois de voltarem a revisar.
    skipped: int
    # O evento do grupo foi aprovado junto.
    event_approved: bool = False


@dataclass
class _Photo:
    item_id: int
    content_hash: str
    status: str
    suggested_tags: list[str]
    review: PhotoReview | None
    state: PhotoState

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
            *_group_conditions(parse_group_key(cast(str, target.group))),
            _filter_condition(target.filter),
        ]
    rows = session.execute(
        _reviewable(
            select(
                InventoryItem.id,
                ClassificationResult.content_hash,
                ClassificationResult.status,
                ClassificationResult.suggested_tags,
                PhotoReview,
                _photo_state().label("state"),
            )
        )
        .where(*conditions)
        .order_by(InventoryItem.path)
    )
    return [_Photo(*row) for row in rows]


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


def reject(session: Session, target: ReviewTarget) -> ReviewActionResult:
    changed = 0
    for photo in _load_photos(session, target):
        if photo.state != "rejected":
            _write(session, photo, "rejected", photo.tags)
            changed += 1
    session.commit()
    return ReviewActionResult(changed=changed, skipped=0)


def revert(session: Session, target: ReviewTarget) -> ReviewActionResult:
    """A foto volta a "a revisar": a decisão sai e a sugestão do modelo vale de novo."""
    changed = 0
    for photo in _load_photos(session, target):
        if photo.review is None:
            continue
        changed += photo.state != "to_review"
        session.delete(photo.review)
    session.commit()
    return ReviewActionResult(changed=changed, skipped=0)


def revert_rejected_at(database: StateDatabase, path: str) -> None:
    """A foto rejeitada que voltou do lixo para a entrada volta a "a revisar": a rejeição sai e a
    sugestão do modelo vale de novo."""
    with database.session() as session:
        item_ids = select(InventoryItem.id).where(InventoryItem.path == path)
        session.execute(
            delete(PhotoReview).where(
                PhotoReview.item_id.in_(item_ids), PhotoReview.state == "rejected"
            )
        )
        session.commit()


def _new_tags(current: list[str], mode: TagMode, tags: list[str]) -> list[str]:
    match mode:
        case "replace":
            return list(dict.fromkeys(tags))
        case "add":
            return list(dict.fromkeys([*current, *tags]))
        case "remove":
            return [tag for tag in current if tag not in tags]


def change_tags(
    session: Session, target: ReviewTarget, mode: TagMode, tags: list[str]
) -> ReviewActionResult:
    """Troca, acrescenta ou tira tags: a foto cujas tags mudam fica editada, e a rejeitada fica
    como estava."""
    changed = skipped = 0
    for photo in _load_photos(session, target):
        if photo.state == "rejected":
            skipped += 1
            continue
        new_tags = _new_tags(photo.tags, mode, tags)
        if new_tags != photo.tags:
            _write(session, photo, "edited", new_tags)
            changed += 1
    session.commit()
    return ReviewActionResult(changed=changed, skipped=skipped)


# --- a revisão do evento -----------------------------------------------------------------------


class EventReviewRequest(BaseModel):
    action: EventAction
    # O tipo em `set_type`: um filho existente do ramo ou um nome novo.
    name: str | None = None


def suggested_type_name(event: Event) -> str | None:
    """O nome do tipo que o modelo sugeriu para o evento; nulo sem sugestão."""
    if event.status != "suggestion":
        return None
    return event.suggested_name if event.is_new else event.event_type


def _event_tag(branch: str, children: list[str], name: str) -> tuple[str, bool]:
    """O caminho da tag do evento e se ela é nova: o nome de um filho existente vira esse
    filho; o resto precisa ter de 1 a 60 caracteres e nenhuma barra."""
    name = name.strip()
    if name in children:
        return f"{branch}/{name}", False
    if not name or "/" in name or len(name) > MAX_EVENT_NAME_LENGTH:
        raise ReviewError(
            f'O nome do tipo precisa ter de 1 a {MAX_EVENT_NAME_LENGTH} caracteres, sem "/".'
        )
    return f"{branch}/{name}", True


def _save_event_review(
    session: Session,
    event: Event,
    state: EventReviewState,
    tag_path: str | None,
    is_new: bool,
) -> None:
    review = session.scalar(select(EventReview).where(EventReview.signature == event.signature))
    if review is None:
        review = EventReview(signature=event.signature)
        session.add(review)
    review.state = state
    review.tag_path = tag_path
    review.is_new = is_new
    review.answer_status = event.status
    review.answer_event_type = event.event_type
    review.answer_suggested_name = event.suggested_name


def review_event(
    session: Session,
    event: Event,
    request: EventReviewRequest,
    *,
    branch: str,
    children: list[str],
) -> None:
    """Grava a decisão sobre o evento: a sugestão do modelo, um tipo escolhido ou digitado, "sem
    evento", ou a volta para "a revisar"."""
    match request.action:
        case "revert":
            session.execute(delete(EventReview).where(EventReview.signature == event.signature))
        case "no_event":
            _save_event_review(session, event, "no_event", None, False)
        case "approve_suggestion":
            name = suggested_type_name(event)
            if name is None:
                raise ReviewError("O evento não tem sugestão do modelo.")
            tag_path, is_new = _event_tag(branch, children, name)
            _save_event_review(session, event, "approved", tag_path, is_new)
        case "set_type":
            tag_path, is_new = _event_tag(branch, children, request.name or "")
            _save_event_review(session, event, "approved", tag_path, is_new)
    session.commit()


def approve(
    session: Session,
    target: ReviewTarget,
    *,
    branch: str | None,
    children: list[str] | None,
) -> ReviewActionResult:
    """Aprova as fotos a revisar e as editadas, cada uma com as tags que tem agora; a rejeitada
    segue rejeitada. No grupo de um evento visto em "A revisar", o evento também é aprovado, se
    tem sugestão válida e ainda está a revisar. Sem ramo de eventos na árvore (`children` nulo)
    só as fotos são aprovadas."""
    changed = skipped = 0
    for photo in _load_photos(session, target):
        if photo.state == "rejected":
            skipped += 1
        elif photo.state != "approved":
            _write(session, photo, "approved", photo.tags)
            changed += 1

    event_approved = False
    group = None if target.group is None else parse_group_key(target.group)
    if group is not None and group.kind == "event" and target.filter == "pending":
        event = session.get(Event, int(cast(str, group.ref)))
        if event is not None and branch is not None and children is not None:
            review = session.scalar(
                select(EventReview).where(EventReview.signature == event.signature)
            )
            if (
                suggested_type_name(event) is not None
                and _valid_event_decision(event, review) is None
            ):
                request = EventReviewRequest(action="approve_suggestion")
                review_event(session, event, request, branch=branch, children=children)
                event_approved = True
    session.commit()
    return ReviewActionResult(changed=changed, skipped=skipped, event_approved=event_approved)


# --- as tags finais, para a gravação dos sidecars ----------------------------------------------


@dataclass(frozen=True)
class ApprovedPhoto:
    item_id: int
    path: str
    # As tags da foto e, depois delas, a do evento aprovado; vazia quando a foto foi aprovada sem
    # tag.
    tags: tuple[str, ...]


@dataclass(frozen=True)
class ReviewOutcome:
    """O que a revisão decidiu, no que vale agora: decisão vencida não conta."""

    approved: list[ApprovedPhoto]
    # As fotos rejeitadas, em ordem de caminho.
    rejected: list[int]
    # As tags de evento aprovadas que ainda não existem na árvore do digiKam, em uso por alguma
    # foto aprovada.
    new_event_tags: list[str]


def review_outcome(session: Session) -> ReviewOutcome:
    """Para cada foto aprovada, a lista final de caminhos de tag (as tags dela mais a tag do
    evento aprovado, se houver), e a lista das rejeitadas."""
    state = _photo_state()
    rows = session.execute(
        _reviewable(
            select(
                InventoryItem.id, InventoryItem.path, state, PhotoReview.tags, Event, EventReview
            )
        )
        .outerjoin(Event, Event.id == EventMember.event_id)
        .outerjoin(EventReview, EventReview.signature == Event.signature)
        .where(state.in_(("approved", "rejected")))
        .order_by(InventoryItem.path, InventoryItem.id)
    )
    approved: list[ApprovedPhoto] = []
    rejected: list[int] = []
    new_event_tags: dict[str, None] = {}
    for item_id, path, photo_state, tags, event, event_review in rows:
        if photo_state == "rejected":
            rejected.append(item_id)
            continue
        final = list(tags)
        decision = None if event is None else _valid_event_decision(event, event_review)
        if decision is not None and decision.tag_path is not None:
            if decision.tag_path not in final:
                final.append(decision.tag_path)
            if decision.is_new:
                new_event_tags[decision.tag_path] = None
        approved.append(ApprovedPhoto(item_id=item_id, path=path, tags=tuple(final)))
    return ReviewOutcome(approved, rejected, list(new_event_tags))
