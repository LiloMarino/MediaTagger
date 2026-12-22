"""Rotas da revisão, sob `/api/review`: o rascunho vive no estado do app e nada toca a mídia."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from .. import config as config_store
from ..api import (
    Catalog,
    CatalogReader,
    get_database,
    get_jobs,
    load_config_or_400,
    read_library_or_400,
)
from ..catalog import catalog_configured, missing_catalog_message, uses_digikam
from ..classification.new_tag import level_zero_for_tag
from ..config import AppConfig, ConfigError
from ..digikam.db import Tag
from ..folders.tags import add_known_tags, clean_list_path
from ..jobs import JobRunner
from ..state import StateDatabase
from ..tagpaths import find_tag, normalize_tag_path
from . import service
from .service import (
    PHOTOS_PAGE_SIZE,
    Decision,
    LevelZeroResult,
    PhotoFilter,
    ReviewActionResult,
    ReviewError,
    ReviewGroups,
    ReviewPhotoDraft,
    ReviewPhotoPage,
    ReviewSituation,
    ReviewSummary,
    ReviewTagsResult,
    ReviewTarget,
    SuggestedTags,
    SuggestionDecision,
    TagMode,
    UntaggedResult,
    approved_photos,
)

router = APIRouter(prefix="/api/review", generate_unique_id_function=lambda route: route.name)

Database = Annotated[StateDatabase, Depends(get_database)]
Jobs = Annotated[JobRunner, Depends(get_jobs)]


class ChangeTagsRequest(BaseModel):
    target: ReviewTarget
    # Com o digiKam, só `replace`; sem ele, também `add` e `remove`.
    mode: TagMode
    # Caminhos da árvore do digiKam (ou, sem ele, da lista de tags do app, onde uma tag nova entra
    # na lista); a lista pode ser vazia.
    tags: list[str]


class RestoreTagsRequest(BaseModel):
    # O `previous` que a troca de tags devolveu.
    previous: list[ReviewPhotoDraft]


class ActionRequest(BaseModel):
    target: ReviewTarget


class DecideRequest(ActionRequest):
    decision: Decision
    # A alternativa do modelo que vira a tag do grupo, em `alternative`.
    tag: str | None = None
    # O nome do filho novo, em `accept`: exigido ao aprovar fotos a revisar de um grupo com tag
    # nova, onde o caminho da tag é o ramo que o modelo propôs mais este nome; opcional num grupo
    # que pede complemento, onde o filho nasce sob a tag do tipo.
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


def _suggestible_tags(config: AppConfig, catalog: CatalogReader) -> tuple[Tag, ...]:
    if not catalog_configured(config):
        raise HTTPException(status_code=400, detail=missing_catalog_message(config))
    return read_library_or_400(config, catalog, with_items=False).suggestible_tags


def _library_tag_paths(config: AppConfig, catalog: CatalogReader) -> list[str]:
    """Todas as tags da árvore do digiKam (ou da lista do app), as que o modelo não sugere
    inclusive."""
    return [tag.path for tag in read_library_or_400(config, catalog, with_items=False).tags]


def _approved_tags(database: StateDatabase) -> set[str]:
    with database.session() as session:
        return {tag for photo in approved_photos(session) for tag in photo.tags}


def _list_new_approved_tags(
    config: AppConfig, database: StateDatabase, before: set[str] | None
) -> None:
    """Sem o digiKam, a tag que a ação aprovou e a lista do app não tem entra nela."""
    if before is None or uses_digikam(config):
        return
    added = _approved_tags(database) - before
    if added:
        with database.session() as session:
            add_known_tags(session, sorted(added))


def _approved_before(config: AppConfig, database: StateDatabase) -> set[str] | None:
    return None if uses_digikam(config) else _approved_tags(database)


@router.get("/summary")
def get_review_summary(database: Database) -> ReviewSummary:
    with database.session() as session:
        return service.summarize(session)


@router.get("/groups")
def list_review_groups(
    database: Database, catalog: Catalog, situation: ReviewSituation = "model"
) -> ReviewGroups:
    """Os grupos da situação pedida pelo tempo, com a resposta do modelo, e a contagem de grupos de
    cada situação; as fotos vêm por página. Sem banco do digiKam escolhido (ou, sem o digiKam, sem
    a Biblioteca), não há como saber quais tags faltam na árvore e nenhum grupo está em
    `suggested`."""
    config = load_config_or_400()
    known_tags = _library_tag_paths(config, catalog) if catalog_configured(config) else None
    with database.session() as session:
        return service.list_groups(session, situation, known_tags)


@router.get("/suggested-tags")
def list_suggested_tags(database: Database, catalog: Catalog) -> SuggestedTags:
    """As tags ideais que o digiKam (ou a lista do app) não tem: pedidas por 2 ou mais grupos
    (lista do topo) e por um grupo só (cartão do grupo). Sem de onde ler a árvore, não há como
    saber o que falta e a lista vem vazia."""
    config = load_config_or_400()
    if not catalog_configured(config):
        return SuggestedTags(shared=[], single=[])
    known = _library_tag_paths(config, catalog)
    with database.session() as session:
        return service.suggested_tags(session, known)


@router.post("/suggested-tags/decide")
def decide_suggested_tag(
    body: SuggestedTagDecisionRequest, database: Database, jobs: Jobs, catalog: Catalog
) -> ReviewActionResult:
    """Aprova (`create`, ou `rename` com outro caminho) a tag sugerida para todos os grupos que a
    pediram, ou a recusa. Com o digiKam, a tag só nasce nele na Aplicação; sem ele, a tag aprovada
    entra na lista do app."""
    config = load_config_or_400()
    known = _library_tag_paths(config, catalog)
    before = _approved_before(config, database)
    try:
        with database.session() as session:
            result = service.decide_suggested_tag(
                session, known, body.key, body.decision, body.new_name
            )
    except ReviewError as error:
        raise _bad_request(error) from error
    _list_new_approved_tags(config, database, before)
    _hand_to_queue(jobs, database, result)
    return result


@router.get("/photos")
def list_review_photos(
    database: Database,
    group: str,
    filter: PhotoFilter = "all",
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


@router.post("/decide")
def decide_group(body: DecideRequest, database: Database, jobs: Jobs) -> ReviewActionResult:
    """Decide as fotos a revisar do alvo: aceita a sugestão, troca a tag do grupo por uma
    alternativa do modelo ou aprova sem tag. A tag nova aprovada vai para a fila do nível 0 nos
    grupos dela e, sem o digiKam, entra na lista do app."""
    # A configuração ilegível não impede decidir: vale como o modo com o digiKam, que não a lê.
    try:
        config = config_store.load_config()
    except ConfigError:
        config = AppConfig()
    before = _approved_before(config, database)
    try:
        with database.session() as session:
            result = service.decide(
                session,
                body.target,
                body.decision,
                tag=body.tag,
                new_tag_name=body.new_tag_name,
            )
    except ReviewError as error:
        raise _bad_request(error) from error
    _list_new_approved_tags(config, database, before)
    _hand_to_queue(jobs, database, result)
    return result


@router.post("/leave-untagged")
def leave_untagged(database: Database) -> UntaggedResult:
    """Aprova sem tag as fotos a revisar dos grupos que o modelo não resolveu."""
    with database.session() as session:
        return service.leave_unresolved_untagged(session)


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
def change_photo_tags(
    body: ChangeTagsRequest, database: Database, catalog: Catalog
) -> ReviewTagsResult:
    """Troca as tags das fotos pelas escolhidas, cada uma na árvore do digiKam. Sem o digiKam,
    também acrescenta ou tira tags, e a tag nova acrescentada entra na lista do app."""
    config = load_config_or_400()
    tags = body.tags
    if uses_digikam(config):
        # Com o digiKam, a rota só troca as tags: acrescentar e tirar é feito nele (o 422 é o de um
        # modo que a rota não conhece).
        if body.mode != "replace":
            raise HTTPException(
                status_code=422,
                detail="Com o digiKam, acrescentar e tirar tags é feito no digiKam.",
            )
        known = {tag.path for tag in _suggestible_tags(config, catalog)}
        unknown = [tag for tag in tags if tag not in known]
        if unknown:
            raise HTTPException(
                status_code=400,
                detail=f'A tag "{unknown[0]}" não existe na árvore do digiKam.',
            )
    elif body.mode != "remove":
        tags = _listed_or_new(config, catalog, database, tags)
    try:
        with database.session() as session:
            return service.change_tags(session, body.target, tags, body.mode)
    except ReviewError as error:
        raise _bad_request(error) from error


def _listed_or_new(
    config: AppConfig, catalog: CatalogReader, database: StateDatabase, tags: list[str]
) -> list[str]:
    """As tags escolhidas sem o digiKam: a da lista do app vale como está; a nova, com o caminho
    aparado, entra na lista. 400 para o caminho que não vale."""
    known = set(_library_tag_paths(config, catalog))
    cleaned: list[str] = []
    for tag in tags:
        if tag in known:
            cleaned.append(tag)
            continue
        path = clean_list_path(tag)
        if path is None:
            raise HTTPException(status_code=400, detail=f'A tag "{tag}" não é um caminho válido.')
        # A que só difere em caixa ou acento de uma tag da lista vira essa tag.
        cleaned.append(find_tag(path, known) or path)
    new = [tag for tag in cleaned if tag not in known]
    if new:
        with database.session() as session:
            add_known_tags(session, new)
    return list(dict.fromkeys(cleaned))


@router.post("/tags/restore")
def restore_photo_tags(body: RestoreTagsRequest, database: Database) -> ReviewActionResult:
    """Desfaz uma troca de tags: cada foto volta ao rascunho e ao estado de antes."""
    with database.session() as session:
        return service.restore_tags(session, body.previous)
