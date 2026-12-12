"""Rotas da árvore de tags do digiKam, sob `/api/library`."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..api import load_config_or_400, read_library_or_400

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
def list_library_tags() -> list[LibraryTag]:
    """A árvore de tags do digiKam sem o ramo interno e sem as pessoas, em ordem de caminho."""
    config = load_config_or_400()
    if not config.digikam.database.strip():
        raise HTTPException(status_code=400, detail="Escolha o banco do digiKam na Configuração.")
    library = read_library_or_400(config, with_items=False)
    return tag_list([tag.path for tag in library.suggestible_tags])
