"""Leitor do banco do digiKam: um snapshot por leitura, e dele saem tipos simples (D2, D4)."""

import os
import sqlite3
import tempfile
import threading
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import unquote

from ..config import state_dir
from .volumes import DriveSerials, list_drive_serials

# A versão do esquema (`Settings.DBVersion`) com que a leitura foi testada: a do digiKam 9.
TESTED_DB_VERSION = "16"
SNAPSHOT_NAME = "digikam-snapshot.db"

# `Images.status`: 1 é o arquivo que está no disco; o 4 é o que já saiu.
STATUS_VISIBLE = 1
# `Images.category`.
CATEGORY_PHOTO = 1
CATEGORY_VIDEO = 2

# Propriedades da `TagProperties` que tiram a tag da lista sugerível.
INTERNAL_PROPERTY = "internalTag"
PERSON_PROPERTIES = ("person", "unknownPerson", "unconfirmedPerson", "ignoredPerson")

MediaKind = Literal["photo", "video"]

# Tirar o snapshot e lê-lo é uma operação só: as leituras do app (diagnóstico, configuração,
# trabalhos) trocam o mesmo arquivo, e a troca precisa de um dono por vez.
_snapshot_lock = threading.Lock()


@dataclass(frozen=True)
class Tag:
    id: int
    # 0 nas tags de primeiro nível.
    pid: int
    name: str
    # `A/B/C`, com o nome exato do banco: acento e maiúscula contam (D3).
    path: str


@dataclass(frozen=True)
class AlbumRoot:
    id: int
    # O que o banco guarda: `identifier` e `specificPath`.
    identifier: str
    specific_path: str
    # A pasta no disco; `None` quando o volume não foi encontrado.
    path: Path | None


@dataclass(frozen=True)
class MediaItem:
    id: int
    kind: MediaKind
    path: Path
    # O caminho de cada tag do item, de qualquer ramo (inclusive pessoa e interno).
    tags: tuple[str, ...]


@dataclass(frozen=True)
class DigikamLibrary:
    schema_version: str | None
    tags: tuple[Tag, ...]
    # A lista fechada da D4: a árvore sem o ramo interno e sem as pessoas.
    suggestible_tags: tuple[Tag, ...]
    # As tags de pessoa e o nó que só tem pessoas embaixo: o que separa "só pessoas" de "sem tag".
    person_tags: tuple[Tag, ...]
    roots: tuple[AlbumRoot, ...]
    # Vazio quando a leitura pede só o catálogo (`with_items=False`).
    items: tuple[MediaItem, ...]
    warnings: tuple[str, ...]


def snapshot_path() -> Path:
    return state_dir() / SNAPSHOT_NAME


def take_snapshot(database: Path, target: Path | None = None) -> Path:
    """Copia o banco, com o que ainda está no WAL, pela API de backup do SQLite."""
    target = target or snapshot_path()
    handle, temp_name = tempfile.mkstemp(prefix=f"{target.name}.", suffix=".tmp", dir=target.parent)
    os.close(handle)
    temp = Path(temp_name)
    try:
        with (
            closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as source,
            closing(sqlite3.connect(temp)) as copy,
        ):
            source.backup(copy)
            # O cabeçalho copiado diz "WAL": o snapshot volta ao modo comum para ser um arquivo
            # único, sem `-wal` e `-shm` que sobrevivam à troca do arquivo.
            copy.execute("PRAGMA journal_mode = DELETE")
        # O anterior só é substituído com a cópia nova inteira: uma falha no meio da cópia deixa
        # o último snapshot válido no lugar.
        os.replace(temp, target)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    return target


@contextmanager
def _open_snapshot(path: Path) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as connection:
        yield connection


def _tag_paths(rows: list[tuple[int, int | None, str]]) -> dict[int, str]:
    names = {tag_id: (pid or 0, name) for tag_id, pid, name in rows}
    paths: dict[int, str] = {}

    def build(tag_id: int) -> str:
        if tag_id in paths:
            return paths[tag_id]
        parts: list[str] = []
        seen: set[int] = set()
        current = tag_id
        # Um `pid` que aponta para uma tag ausente ou para um ciclo encerra o caminho ali.
        while current in names and current not in seen:
            seen.add(current)
            pid, name = names[current]
            parts.append(name)
            current = pid
        paths[tag_id] = "/".join(reversed(parts))
        return paths[tag_id]

    for tag_id in names:
        build(tag_id)
    return paths


def read_schema_version(connection: sqlite3.Connection) -> str | None:
    row = connection.execute("SELECT value FROM Settings WHERE keyword = 'DBVersion'").fetchone()
    return None if row is None or row[0] is None else str(row[0]).strip()


def read_tags(connection: sqlite3.Connection) -> tuple[Tag, ...]:
    rows = connection.execute("SELECT id, pid, name FROM Tags ORDER BY id").fetchall()
    paths = _tag_paths(rows)
    return tuple(Tag(id, pid or 0, name, paths[id]) for id, pid, name in rows)


def _tag_ids_with(connection: sqlite3.Connection, properties: tuple[str, ...]) -> set[int]:
    marks = ", ".join("?" for _ in properties)
    rows = connection.execute(
        f"SELECT DISTINCT tagid FROM TagProperties WHERE property IN ({marks})", properties
    ).fetchall()
    return {row[0] for row in rows}


def _excluded_and_person_ids(
    connection: sqlite3.Connection, tags: tuple[Tag, ...]
) -> tuple[set[int], set[int]]:
    """Os ids fora da lista sugerível e, à parte, os de pessoa: a tag de pessoa e o nó que só tem
    pessoas embaixo."""
    children: dict[int, list[int]] = {}
    for tag in tags:
        children.setdefault(tag.pid, []).append(tag.id)

    persons = _tag_ids_with(connection, PERSON_PROPERTIES)
    internal: set[int] = set()
    pending = list(_tag_ids_with(connection, (INTERNAL_PROPERTY,)))
    while pending:
        tag_id = pending.pop()
        if tag_id not in internal:
            internal.add(tag_id)
            pending.extend(children.get(tag_id, []))

    excluded: dict[int, bool] = {}
    person_like: dict[int, bool] = {}

    def is_excluded(tag_id: int, trail: frozenset[int] = frozenset()) -> bool:
        if tag_id in excluded:
            return excluded[tag_id]
        if tag_id in internal or tag_id in persons:
            result = True
        else:
            below = [child for child in children.get(tag_id, []) if child not in trail]
            # Um nó cujos descendentes são todos excluídos (a raiz do ramo de pessoas, que não tem
            # propriedade nenhuma) sai junto; o nó com ao menos um filho sugerível fica.
            result = bool(below) and all(is_excluded(child, trail | {tag_id}) for child in below)
        excluded[tag_id] = result
        return result

    def is_person(tag_id: int, trail: frozenset[int] = frozenset()) -> bool:
        if tag_id in person_like:
            return person_like[tag_id]
        if tag_id in persons:
            result = True
        elif tag_id in internal:
            result = False
        else:
            below = [child for child in children.get(tag_id, []) if child not in trail]
            result = bool(below) and all(is_person(child, trail | {tag_id}) for child in below)
        person_like[tag_id] = result
        return result

    excluded_ids = {tag.id for tag in tags if is_excluded(tag.id)}
    person_ids = {tag.id for tag in tags if is_person(tag.id)}
    return excluded_ids, person_ids


def suggestible_tags(connection: sqlite3.Connection, tags: tuple[Tag, ...]) -> tuple[Tag, ...]:
    """A árvore sem o ramo interno e sem as pessoas, e sem o nó que só tem pessoas embaixo."""
    excluded_ids, _ = _excluded_and_person_ids(connection, tags)
    return tuple(tag for tag in tags if tag.id not in excluded_ids)


def person_tags(connection: sqlite3.Connection, tags: tuple[Tag, ...]) -> tuple[Tag, ...]:
    """As tags de pessoa e o nó que só tem pessoas embaixo."""
    _, person_ids = _excluded_and_person_ids(connection, tags)
    return tuple(tag for tag in tags if tag.id in person_ids)


def branch_children(tags: tuple[Tag, ...], branch: str) -> list[str] | None:
    """Os nomes dos filhos diretos da tag de caminho `branch`, na ordem da árvore; `None` quando a
    tag não existe em `tags`."""
    parent = next((tag for tag in tags if tag.path == branch), None)
    if parent is None:
        return None
    return [tag.name for tag in tags if tag.pid == parent.id]


def _volume_path(identifier: str, drives: DriveSerials) -> Path | None:
    """A raiz do volume que o `identifier` aponta, ou `None` se ele não está na máquina."""
    scheme, _, query = identifier.partition("?")
    if scheme != "volumeid:":
        return None
    values: dict[str, str] = {}
    for pair in query.split("&"):
        key, _, value = pair.partition("=")
        values[key] = unquote(value)
    if "path" in values:
        return Path(values["path"])
    serial = values.get("uuid", "").lower()
    drive = drives().get(serial) if serial else None
    return Path(f"{drive}/") if drive else None


def read_roots(connection: sqlite3.Connection, drives: DriveSerials) -> tuple[AlbumRoot, ...]:
    rows = connection.execute(
        "SELECT id, identifier, specificPath FROM AlbumRoots ORDER BY id"
    ).fetchall()
    roots: list[AlbumRoot] = []
    for root_id, identifier, specific_path in rows:
        identifier, specific_path = identifier or "", specific_path or ""
        volume = _volume_path(identifier, drives)
        path = volume / specific_path.strip("/") if volume else None
        roots.append(AlbumRoot(root_id, identifier, specific_path, path))
    return tuple(roots)


def read_items(
    connection: sqlite3.Connection, roots: tuple[AlbumRoot, ...], tags: tuple[Tag, ...]
) -> tuple[MediaItem, ...]:
    tag_paths = {tag.id: tag.path for tag in tags}
    item_tags: dict[int, list[str]] = {}
    for image_id, tag_id in connection.execute("SELECT imageid, tagid FROM ImageTags"):
        if tag_id in tag_paths:
            item_tags.setdefault(image_id, []).append(tag_paths[tag_id])

    folders = {root.id: root.path for root in roots if root.path is not None}
    kinds: dict[int, MediaKind] = {CATEGORY_PHOTO: "photo", CATEGORY_VIDEO: "video"}
    rows = connection.execute(
        """
        SELECT Images.id, Images.name, Images.category, Albums.albumRoot, Albums.relativePath
        FROM Images JOIN Albums ON Albums.id = Images.album
        WHERE Images.status = ? AND Images.category IN (?, ?)
        ORDER BY Images.id
        """,
        (STATUS_VISIBLE, CATEGORY_PHOTO, CATEGORY_VIDEO),
    )
    items: list[MediaItem] = []
    for image_id, name, category, root_id, relative_path in rows:
        folder = folders.get(root_id)
        if folder is None:
            continue
        path = folder / (relative_path or "").strip("/") / name
        tags_of_item = tuple(sorted(item_tags.get(image_id, [])))
        items.append(MediaItem(image_id, kinds[category], path, tags_of_item))
    return tuple(items)


def _warnings(version: str | None, roots: tuple[AlbumRoot, ...]) -> tuple[str, ...]:
    warnings: list[str] = []
    if version is None:
        warnings.append("O banco não informa a versão do esquema (DBVersion).")
    elif version != TESTED_DB_VERSION:
        warnings.append(
            f"A versão do esquema do banco é {version}; a testada é {TESTED_DB_VERSION} "
            "(digiKam 9). A leitura segue, mas pode divergir."
        )
    for root in roots:
        if root.path is None:
            warnings.append(
                f"A raiz da coleção {root.specific_path or root.identifier} não foi encontrada "
                "em nenhum disco; as mídias dela ficam de fora."
            )
    return tuple(warnings)


def read_library(
    database: Path, *, drives: DriveSerials | None = None, with_items: bool = True
) -> DigikamLibrary:
    """Tira um snapshot novo e lê dele: uma tag criada no digiKam entra sem configuração."""
    drives = drives or list_drive_serials
    with _snapshot_lock:
        snapshot = take_snapshot(database)
        with _open_snapshot(snapshot) as connection:
            version = read_schema_version(connection)
            tags = read_tags(connection)
            roots = read_roots(connection, drives)
            items = read_items(connection, roots, tags) if with_items else ()
            suggestible = suggestible_tags(connection, tags)
            people = person_tags(connection, tags)
    return DigikamLibrary(
        version, tags, suggestible, people, roots, items, _warnings(version, roots)
    )


def collection_roots(database: Path) -> list[str]:
    """As pastas das raízes da coleção que existem em disco, lidas de um snapshot novo do banco."""
    library = read_library(database, with_items=False)
    return [str(root.path) for root in library.roots if root.path is not None]
