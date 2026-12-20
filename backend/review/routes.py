"""Rotas da revisão, sob `/api/review`: o rascunho vive no estado do app e nada toca a mídia."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from ..api import get_database, get_jobs, load_config_or_400, read_library_or_400
from ..classification.new_tag import level_zero_for_tag
from ..config import AppConfig
from ..digikam.db import Tag
from ..jobs import JobRunner
from ..state import StateDatabase
from ..tagpaths import normalize_tag_path
from . import service
from .service import (
    PHOTOS_PAGE_SIZE,
    LevelZeroResult,
    PresentTag,
    ReviewActionResult,
    ReviewError,
    ReviewFilter,
    ReviewGroups,
    ReviewPhotoDraft,
    ReviewPhotoPage,
    ReviewSummary,
    ReviewTagsResult,
    ReviewTarget,
    SuggestedTags,
    SuggestionDecision,
    TagMode,
)

router = APIRouter(prefix="/api/review", generate_unique_id_function=lambda route: route.name)

Database = Annotated[StateDatabase, Depends(get_database)]
Jobs = Annotated[JobRunner, Depends(get_jobs)]


class ChangeTagsRequest(BaseModel):
    target: ReviewTarget
    mode: TagMode
    # Caminhos da árvore do digiKam; em `replace` a lista pode ser vazia.
    tags: list[str]


class SwapGroupTagRequest(BaseModel):
    target: ReviewTarget
    # A tag da árvore do digiKam que passa a ser a do grupo (uma alternativa do modelo).
    tag: str


class RestoreTagsRequest(BaseModel):
    # O `previous` que a troca de tags devolveu.
    previous: list[ReviewPhotoDraft]


class ActionRequest(BaseModel):
    target: ReviewTarget


class ApproveRequest(ActionRequest):
    # O nome do filho novo: exigido ao aprovar fotos a revisar de um grupo com tag nova, onde o
    # caminho da tag é o ramo que o modelo propôs mais este nome; opcional num grupo que pede
    # complemento, onde o filho nasce sob a tag do tipo.
    new_tag_name: str | None = None


class SuggestedTagDecisionRequest(BaseModel):
    # A chave da tag sugerida que o GET devolveu.
    key: str
    decision: SuggestionDecision
    # O caminho novo, em `rename`.
    new_name: str | None = None


def _bad_request(error: ReviewError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(error))


def _hand_to_queue(jobs: JobRunner, database: StateDatabase, result: LevelZeroResult) -> None:
    """Entrega à fila o nível 0 de cada tag que a ação trouxe ou retirou, com a sessão já fechada:
    a tarefa lê o banco do estado de quando chega a vez dela."""
    for tag in result.level_zero_tags:
        jobs.submit(
            "level_zero_tag",
            level_zero_for_tag(database, tag),
            dedupe_key=normalize_tag_path(tag),
        )


def _suggestible_tags(config: AppConfig) -> tuple[Tag, ...]:
    if not config.digikam.database.strip():
        raise HTTPException(status_code=400, detail="Escolha o banco do digiKam na Configuração.")
    return read_library_or_400(config, with_items=False).suggestible_tags


def _library_tag_paths(config: AppConfig) -> list[str]:
    """Todas as tags da árvore do digiKam, as que o modelo não sugere inclusive."""
    return [tag.path for tag in read_library_or_400(config, with_items=False).tags]


@router.get("/summary")
def get_review_summary(database: Database) -> ReviewSummary:
    with database.session() as session:
        return service.summarize(session)


@router.get("/groups")
def list_review_groups(
    database: Database, filter: ReviewFilter = "pending", attention_only: bool = False
) -> ReviewGroups:
    """Os grupos pelo tempo, com a resposta do modelo e as contagens; as fotos vêm por página. Com
    `attention_only`, só os grupos em que o modelo pede atenção."""
    with database.session() as session:
        return service.list_groups(session, filter, attention_only=attention_only)


@router.get("/suggested-tags")
def list_suggested_tags(database: Database) -> SuggestedTags:
    """As tags ideais que o digiKam não tem: pedidas por 2 ou mais grupos (lista do topo) e por um
    grupo só (cartão do grupo). Sem banco do digiKam escolhido, não há como saber o que falta na
    árvore e a lista vem vazia."""
    config = load_config_or_400()
    if not config.digikam.database.strip():
        return SuggestedTags(shared=[], single=[])
    with database.session() as session:
        return service.suggested_tags(session, _library_tag_paths(config))


@router.post("/suggested-tags/decide")
def decide_suggested_tag(
    body: SuggestedTagDecisionRequest, database: Database, jobs: Jobs
) -> ReviewActionResult:
    """Aprova (`create`, ou `rename` com outro caminho) a tag sugerida para todos os grupos que a
    pediram, ou a recusa. A tag só nasce no digiKam na Aplicação."""
    config = load_config_or_400()
    try:
        with database.session() as session:
            result = service.decide_suggested_tag(
                session, _library_tag_paths(config), body.key, body.decision, body.new_name
            )
    except ReviewError as error:
        raise _bad_request(error) from error
    _hand_to_queue(jobs, database, result)
    return result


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
def approve_photos(body: ApproveRequest, database: Database, jobs: Jobs) -> ReviewActionResult:
    """Aprova as fotos escolhidas, ou o grupo inteiro, cada uma com as tags que tem agora. A tag
    nova aprovada vai para a fila do nível 0 nos grupos dela."""
    try:
        with database.session() as session:
            result = service.approve(session, body.target, new_tag_name=body.new_tag_name)
    except ReviewError as error:
        raise _bad_request(error) from error
    _hand_to_queue(jobs, database, result)
    return result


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
def revert_photos(body: ActionRequest, database: Database, jobs: Jobs) -> ReviewActionResult:
    """Desfaz a revisão das fotos: elas voltam a "a revisar" com a sugestão do modelo. A tag nova
    que elas sustentavam em outros grupos vai para a fila do nível 0 para ser conferida."""
    try:
        with database.session() as session:
            result = service.revert(session, body.target)
    except ReviewError as error:
        raise _bad_request(error) from error
    _hand_to_queue(jobs, database, result)
    return result


@router.post("/tags")
def change_photo_tags(body: ChangeTagsRequest, database: Database) -> ReviewTagsResult:
    """Troca, acrescenta ou tira tags das fotos. Trocar e acrescentar exigem cada tag na árvore do
    digiKam; tirar vale para qualquer tag que a foto leve."""
    if body.mode != "remove":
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


@router.post("/group-tag")
def swap_group_tag(body: SwapGroupTagRequest, database: Database) -> ReviewTagsResult:
    """Troca a tag que o modelo deu ao grupo por outra da árvore do digiKam, na posição dela; as
    outras tags das fotos ficam."""
    known = {tag.path for tag in _suggestible_tags(load_config_or_400())}
    if body.tag not in known:
        raise HTTPException(
            status_code=400, detail=f'A tag "{body.tag}" não existe na árvore do digiKam.'
        )
    try:
        with database.session() as session:
            return service.swap_group_tag(session, body.target, body.tag)
    except ReviewError as error:
        raise _bad_request(error) from error


@router.post("/tags/present")
def list_present_tags(body: ActionRequest, database: Database) -> list[PresentTag]:
    """As tags que as fotos escolhidas levam, com quantas fotos têm cada uma."""
    try:
        with database.session() as session:
            return service.present_tags(session, body.target)
    except ReviewError as error:
        raise _bad_request(error) from error


@router.post("/tags/restore")
def restore_photo_tags(body: RestoreTagsRequest, database: Database) -> ReviewActionResult:
    """Desfaz uma troca de tags: cada foto volta ao rascunho e ao estado de antes."""
    with database.session() as session:
        return service.restore_tags(session, body.previous)
