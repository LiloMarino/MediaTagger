"""Rotas da lista de tags do modo sem o digiKam, sob `/api/tags`: listar, criar, renomear e apagar.
Nenhuma delas toca um sidecar: o que muda é o que o modelo pode sugerir daí em diante."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..api import Catalog, CatalogReader, get_database, load_config_or_400, read_library_or_400
from ..catalog import catalog_configured, missing_catalog_message, uses_digikam
from ..config import AppConfig
from ..state import StateDatabase
from .tags import TagListError, create_tag, delete_tag, rename_tag

router = APIRouter(prefix="/api/tags", generate_unique_id_function=lambda route: route.name)

Database = Annotated[StateDatabase, Depends(get_database)]


class AppTagInfo(BaseModel):
    # O caminho da tag: `Evento/Natal`.
    path: str
    has_children: bool
    # Quantas mídias da Biblioteca têm a tag dada direto (sem uma tag abaixo dela), na última
    # leitura das pastas.
    usage: int
    # O modelo pode sugerir a tag: a folha e a tag já dada direto a alguma mídia.
    suggestible: bool


class TagList(BaseModel):
    tags: list[AppTagInfo]


class CreateTagRequest(BaseModel):
    path: str


class RenameTagRequest(BaseModel):
    path: str
    new_path: str


class DeleteTagRequest(BaseModel):
    path: str


class DeleteTagResult(TagList):
    # Quantas tags saíram: a escolhida e as que estavam abaixo dela.
    removed: int


def _folders_config() -> AppConfig:
    config = load_config_or_400()
    if uses_digikam(config):
        raise HTTPException(
            status_code=400, detail="Com o digiKam, as tags são criadas e editadas no digiKam."
        )
    if not catalog_configured(config):
        raise HTTPException(status_code=400, detail=missing_catalog_message(config))
    return config


def _tag_list(config: AppConfig, catalog: CatalogReader) -> TagList:
    """A lista em ordem de caminho; na primeira vez, ela nasce com as tags dos sidecars."""
    library = read_library_or_400(config, catalog, with_items=False)
    suggestible = {tag.id for tag in library.suggestible_tags}
    parents = {tag.pid for tag in library.tags}
    return TagList(
        tags=[
            AppTagInfo(
                path=tag.path,
                has_children=tag.id in parents,
                usage=tag.usage,
                suggestible=tag.id in suggestible,
            )
            for tag in sorted(library.tags, key=lambda tag: tag.path)
        ]
    )


@router.get("")
def list_app_tags(catalog: Catalog) -> TagList:
    return _tag_list(_folders_config(), catalog)


@router.post("")
def create_app_tag(body: CreateTagRequest, database: Database, catalog: Catalog) -> TagList:
    """Cria a tag e os ancestrais que faltam."""
    config = _folders_config()
    # A lista nasce antes: uma tag criada na primeira visita não impede a semeadura.
    _tag_list(config, catalog)
    try:
        with database.session() as session:
            create_tag(session, body.path)
    except TagListError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return _tag_list(config, catalog)


@router.post("/rename")
def rename_app_tag(body: RenameTagRequest, database: Database, catalog: Catalog) -> TagList:
    """Troca o caminho da tag e das que estão abaixo dela. Os sidecars já gravados ficam como
    estão."""
    config = _folders_config()
    _tag_list(config, catalog)
    try:
        with database.session() as session:
            rename_tag(session, body.path, body.new_path)
    except TagListError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return _tag_list(config, catalog)


@router.post("/delete")
def delete_app_tag(body: DeleteTagRequest, database: Database, catalog: Catalog) -> DeleteTagResult:
    """Tira a tag e as que estão abaixo dela da lista. Os sidecars já gravados ficam como estão."""
    config = _folders_config()
    _tag_list(config, catalog)
    try:
        with database.session() as session:
            removed = delete_tag(session, body.path)
    except TagListError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return DeleteTagResult(tags=_tag_list(config, catalog).tags, removed=removed)
