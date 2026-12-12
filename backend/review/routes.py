"""Rotas da revisão, sob `/api/review`: o rascunho vive no estado do app e nada toca a mídia."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from ..api import get_database, load_config_or_400, read_library_or_400
from ..classification.models import Event
from ..config import AppConfig
from ..digikam.db import Tag, branch_children
from ..state import StateDatabase
from . import service
from .service import (
    PHOTOS_PAGE_SIZE,
    EventReviewRequest,
    ReviewActionResult,
    ReviewError,
    ReviewEvent,
    ReviewFilter,
    ReviewGroups,
    ReviewPhotoPage,
    ReviewSummary,
    ReviewTarget,
    TagMode,
)

router = APIRouter(prefix="/api/review", generate_unique_id_function=lambda route: route.name)

Database = Annotated[StateDatabase, Depends(get_database)]


class ChangeTagsRequest(BaseModel):
    target: ReviewTarget
    mode: TagMode
    # Caminhos da árvore do digiKam; em `replace` a lista pode ser vazia.
    tags: list[str]


class ActionRequest(BaseModel):
    target: ReviewTarget


def _bad_request(error: ReviewError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(error))


def _suggestible_tags(config: AppConfig) -> tuple[Tag, ...]:
    if not config.digikam.database.strip():
        raise HTTPException(status_code=400, detail="Escolha o banco do digiKam na Configuração.")
    return read_library_or_400(config, with_items=False).suggestible_tags


def _event_branch(config: AppConfig) -> tuple[str | None, list[str] | None]:
    """O ramo de eventos e os tipos que existem nele; nulos sem ramo configurado ou sem o ramo na
    árvore."""
    branch = (config.events.branch or "").strip()
    if not branch or not config.digikam.database.strip():
        return None, None
    return branch, branch_children(_suggestible_tags(config), branch)


@router.get("/summary")
def get_review_summary(database: Database) -> ReviewSummary:
    with database.session() as session:
        return service.summarize(session)


@router.get("/groups")
def list_review_groups(database: Database, filter: ReviewFilter = "pending") -> ReviewGroups:
    """Os grupos da revisão com as contagens e o cabeçalho do evento; as fotos vêm por página."""
    with database.session() as session:
        return service.list_groups(session, filter)


@router.get("/photos")
def list_review_photos(
    database: Database,
    group: str,
    filter: ReviewFilter = "pending",
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = PHOTOS_PAGE_SIZE,
) -> ReviewPhotoPage:
    """Uma página das fotos de um grupo, em ordem de caminho."""
    inbox = load_config_or_400().paths.inbox
    try:
        with database.session() as session:
            return service.list_photos(session, group, filter, inbox, offset=offset, limit=limit)
    except ReviewError as error:
        raise _bad_request(error) from error


@router.post("/approve")
def approve_photos(body: ActionRequest, database: Database) -> ReviewActionResult:
    """Aprova as fotos escolhidas, ou o grupo inteiro, cada uma com as tags que tem agora."""
    branch, children = (None, None)
    if body.target.group is not None and body.target.group.startswith(service.EVENT_KEY_PREFIX):
        branch, children = _event_branch(load_config_or_400())
    try:
        with database.session() as session:
            return service.approve(session, body.target, branch=branch, children=children)
    except ReviewError as error:
        raise _bad_request(error) from error


@router.post("/reject")
def reject_photos(body: ActionRequest, database: Database) -> ReviewActionResult:
    """Marca as fotos como rejeitadas; elas vão para a lixeira na etapa de levar para a
    Biblioteca."""
    try:
        with database.session() as session:
            return service.reject(session, body.target)
    except ReviewError as error:
        raise _bad_request(error) from error


@router.post("/revert")
def revert_photos(body: ActionRequest, database: Database) -> ReviewActionResult:
    """Desfaz a revisão das fotos: elas voltam a "a revisar" com a sugestão do modelo."""
    try:
        with database.session() as session:
            return service.revert(session, body.target)
    except ReviewError as error:
        raise _bad_request(error) from error


@router.post("/tags")
def change_photo_tags(body: ChangeTagsRequest, database: Database) -> ReviewActionResult:
    """Troca, acrescenta ou tira tags das fotos; cada tag precisa existir na árvore do digiKam."""
    known = {tag.path for tag in _suggestible_tags(load_config_or_400())}
    unknown = [tag for tag in body.tags if tag not in known]
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f'A tag "{unknown[0]}" não existe na árvore do digiKam.',
        )
    try:
        with database.session() as session:
            return service.change_tags(session, body.target, body.mode, body.tags)
    except ReviewError as error:
        raise _bad_request(error) from error


@router.post("/events/{event_id}")
def review_event(event_id: int, body: EventReviewRequest, database: Database) -> ReviewEvent:
    """A decisão sobre o evento: aprovar a sugestão, escolher ou digitar o tipo, "sem evento" ou
    voltar para "a revisar"."""
    branch: str | None = None
    children: list[str] | None = None
    if body.action in ("approve_suggestion", "set_type"):
        branch, children = _event_branch(load_config_or_400())
        if branch is None or children is None:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Escolha em Avançado, na Classificação, "
                    "um ramo de eventos que exista no digiKam."
                ),
            )
    try:
        with database.session() as session:
            event = session.get(Event, event_id)
            if event is None:
                raise HTTPException(status_code=404, detail="Evento não encontrado.")
            service.review_event(session, event, body, branch=branch or "", children=children or [])
            return service.event_header(session, event)
    except ReviewError as error:
        raise _bad_request(error) from error
