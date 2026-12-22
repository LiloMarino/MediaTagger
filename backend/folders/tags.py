"""A lista de tags que o app cuida no modo sem o digiKam: cada caminho (`Evento/Natal`) com os
ancestrais, guardada no estado. Mudar a lista não regrava os sidecars que já estão na
Biblioteca."""

import re
from collections.abc import Iterable

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..tagpaths import MAX_SEGMENT_LENGTH, normalize_tag_path
from .models import AppTag

_SPACES = re.compile(r"\s+")
# O que o caminho de uma tag não aceita num segmento: a barra separa os níveis e a barra vertical
# é o separador do `XMP-lr:HierarchicalSubject`.
FORBIDDEN_CHARS = "|"


class TagListError(Exception):
    """O pedido não vale para a lista; a mensagem é o que mostrar."""


def clean_list_path(path: str) -> str | None:
    """O caminho com cada segmento aparado e os espaços colapsados, ou `None` quando algum
    segmento fica vazio, passa de `MAX_SEGMENT_LENGTH` caracteres ou tem `|`."""
    segments = [_SPACES.sub(" ", segment).strip() for segment in path.split("/")]
    for segment in segments:
        if not 0 < len(segment) <= MAX_SEGMENT_LENGTH or FORBIDDEN_CHARS in segment:
            return None
    return "/".join(segments)


def parent_of(path: str) -> str:
    """O caminho do pai; vazio na tag de primeiro nível."""
    return path.rpartition("/")[0]


def with_ancestors(path: str) -> list[str]:
    """`A/B/C` vira `A`, `A/B` e `A/B/C`."""
    parts = path.split("/")
    return ["/".join(parts[: index + 1]) for index in range(len(parts))]


def is_empty(session: Session) -> bool:
    return session.scalars(select(AppTag.id).limit(1)).first() is None


def list_tag_paths(session: Session) -> dict[str, int]:
    """Os caminhos da lista com o id de cada um."""
    return {path: tag_id for tag_id, path in session.execute(select(AppTag.id, AppTag.path))}


def _insert_missing(session: Session, paths: Iterable[str]) -> list[str]:
    """Acrescenta à lista os caminhos e os ancestrais que ela ainda não tem; devolve os
    acrescentados."""
    known = set(list_tag_paths(session))
    added: list[str] = []
    for path in paths:
        cleaned = clean_list_path(path)
        if cleaned is None:
            continue
        for item in with_ancestors(cleaned):
            if item not in known:
                known.add(item)
                added.append(item)
                session.add(AppTag(path=item))
    return added


def seed_tags(session: Session, paths: Iterable[str]) -> None:
    """A lista vazia nasce com as tags dos sidecars da Biblioteca; a que já tem tags é de quem usa e
    fica como está."""
    if not is_empty(session):
        return
    _insert_missing(session, paths)
    session.commit()


def add_known_tags(session: Session, paths: Iterable[str]) -> list[str]:
    """Põe na lista as tags que ainda não estão nela (a tag nova aprovada na Revisão), sem erro para
    a que já existe; devolve as acrescentadas."""
    added = _insert_missing(session, paths)
    session.commit()
    return added


def _find_equivalent(session: Session, path: str) -> str | None:
    key = normalize_tag_path(path)
    for known in list_tag_paths(session):
        if normalize_tag_path(known) == key:
            return known
    return None


def _clean_or_error(path: str) -> str:
    cleaned = clean_list_path(path)
    if cleaned is None:
        raise TagListError(
            f"Escreva a tag como Ramo/Nome, com cada parte de 1 a {MAX_SEGMENT_LENGTH} caracteres "
            "e sem |."
        )
    return cleaned


def create_tag(session: Session, path: str) -> str:
    """Cria a tag (e os ancestrais que faltam); recusa a que já existe, mesmo com outra caixa ou
    acento."""
    cleaned = _clean_or_error(path)
    existing = _find_equivalent(session, cleaned)
    if existing is not None:
        raise TagListError(f'A tag "{existing}" já está na lista.')
    _insert_missing(session, [cleaned])
    session.commit()
    return cleaned


def _subtree(paths: Iterable[str], root: str) -> list[str]:
    return [path for path in paths if path == root or path.startswith(root + "/")]


def rename_tag(session: Session, path: str, new_path: str) -> str:
    """Troca o caminho da tag e de tudo abaixo dela; o novo caminho pode mudar de ramo. Recusa a
    tag que não existe e o caminho novo que já existe fora dela."""
    rows = {row.path: row for row in session.scalars(select(AppTag))}
    if path not in rows:
        raise TagListError(f'A tag "{path}" não está na lista.')
    cleaned = _clean_or_error(new_path)
    if cleaned == path:
        return cleaned
    if cleaned.startswith(path + "/"):
        raise TagListError("Uma tag não pode ir para dentro dela mesma.")
    moving = _subtree(rows, path)
    targets = {old: cleaned + old[len(path) :] for old in moving}
    staying = {normalize_tag_path(known): known for known in rows if known not in targets}
    for target in targets.values():
        clash = staying.get(normalize_tag_path(target))
        if clash is not None:
            raise TagListError(f'A tag "{clash}" já está na lista.')
    for old, target in targets.items():
        rows[old].path = target
    session.flush()
    _insert_missing(session, [cleaned])
    session.commit()
    return cleaned


def delete_tag(session: Session, path: str) -> int:
    """Tira a tag e tudo abaixo dela da lista; devolve quantas saíram."""
    paths = list(list_tag_paths(session))
    if path not in paths:
        raise TagListError(f'A tag "{path}" não está na lista.')
    removed = _subtree(paths, path)
    session.execute(delete(AppTag).where(AppTag.path.in_(removed)))
    session.commit()
    return len(removed)
