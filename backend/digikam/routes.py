"""Rotas das tags do catálogo (o digiKam, ou a lista do app sem ele), sob `/api/library`."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..api import Catalog, load_config_or_400, read_library_or_400
from ..catalog import catalog_configured, missing_catalog_message

router = APIRouter(prefix="/api/library", generate_unique_id_function=lambda route: route.name)


class LibraryTag(BaseModel):
    # O caminho exato da tag na árvore: `Evento/Natal`.
    path: str
    has_children: bool


def tag_list(paths: list[str]) -> list[LibraryTag]:
    """Cada caminho com a marca de quem tem filho entre os próprios `paths`."""
    parents = {path.rpartition("/")[0] for path in paths}
    return [LibraryTag(path=path, has_children=path in parents) for path in sorted(paths)]


@router.get("/tags")
def list_library_tags(catalog: Catalog) -> list[LibraryTag]:
    """As tags que o modelo pode sugerir, em ordem de caminho: da árvore do digiKam sem o ramo
    interno e sem as pessoas, ou da lista do app sem o digiKam."""
    config = load_config_or_400()
    if not catalog_configured(config):
        raise HTTPException(status_code=400, detail=missing_catalog_message(config))
    library = read_library_or_400(config, catalog, with_items=False)
    return tag_list([tag.path for tag in library.suggestible_tags])
