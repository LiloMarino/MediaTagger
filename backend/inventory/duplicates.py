"""A fase "Duplicatas": reúne, entre as mídias da entrada e da Biblioteca, os grupos de cópias
(mesmo conteúdo, ou pHash dentro da tolerância e confirmado nas miniaturas) e guarda cada grupo com
a sua referência. Nada é movido nem apagado: o resultado são só as marcas."""

import hashlib
import os
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, cast

import numpy as np
from pydantic import BaseModel
from sqlalchemy import ColumnElement, CursorResult, Select, delete, func, select
from sqlalchemy.orm import Session

from ..catalog import catalog_configured
from ..config import AppConfig, ConfigError, load_config
from ..state import StateDatabase, utc_now
from .dates import EMBEDDED_SOURCES
from .models import (
    DuplicateGroup,
    DuplicateMember,
    DuplicateReference,
    DuplicateRound,
    InventoryItem,
    KeptDuplicate,
    LibraryHash,
)
from .similarity import ThumbnailComparer
from .thumbnails import original_thumbnail_path, thumbnail_path

PHASE_DUPLICATES = "Duplicatas"
# Quantas comparações de pHash entram numa matriz de uma vez: poucos MB, mesmo com dezenas de
# milhares de fotos na Biblioteca.
MATRIX_CELLS = 4_000_000
PHASH_BITS = 64
NANOSECONDS = 1_000_000_000

LIBRARY = "library"
INBOX = "inbox"
EXACT = "exact"
PERCEPTUAL = "perceptual"
REFERENCE = "reference"
COPY = "copy"
PROTECTED = "protected"

Role = Literal["reference", "copy", "protected"]


class DuplicateSummary(BaseModel):
    """As cópias marcadas na última busca completa."""

    # Grupos com ao menos uma cópia que pode sair, e quantas cópias são.
    groups: int
    copies: int
    exact_in_library: int
    exact_in_inbox: int
    perceptual: int
    # Mídias da entrada com hash de conteúdo que não foram marcadas.
    new: int
    # A busca comparou a entrada com a Biblioteca; sem o banco do digiKam, só a entrada entre si.
    library_compared: bool


@dataclass(frozen=True)
class MediaRecord:
    """Uma mídia (da entrada ou da Biblioteca) com a impressão digital que os grupos comparam."""

    # O id do item no inventário; `None` na Biblioteca.
    item_id: int | None
    path: str
    kind: str
    content_hash: str
    phash: str | None
    width: int
    height: int
    # A miniatura que confere o par; `None` quando a mídia não tem.
    thumbnail: Path | None = None
    size: int = 0
    # Quando a mídia foi feita, em segundos: a data de captura do EXIF e, sem ela, o mtime.
    captured: float = 0.0


# Decide se um par que o pHash apontou é mesmo a mesma foto.
Confirm = Callable[[MediaRecord, MediaRecord], bool]


@dataclass(frozen=True)
class GroupMember:
    record: MediaRecord
    role: Role
    # Em relação à referência; a própria referência é exata com distância 0.
    kind: str
    distance: int

    @property
    def location(self) -> str:
        return INBOX if self.record.item_id is not None else LIBRARY


@dataclass(frozen=True)
class FoundGroup:
    key: str
    # A referência primeiro, depois as outras cópias na ordem de caminho.
    members: tuple[GroupMember, ...]


def _hash_array(records: Sequence[MediaRecord]) -> np.ndarray:
    """Os pHashes (hex de 64 bits) como `uint64`, para comparar vários de uma vez."""
    return np.array([int(record.phash or "0", 16) for record in records], dtype=np.uint64)


def _row_block(columns: int) -> int:
    return max(1, MATRIX_CELLS // max(columns, 1))


def hamming(first: str, second: str) -> int:
    return (int(first, 16) ^ int(second, 16)).bit_count()


def group_key(paths: Sequence[str]) -> str:
    """A identidade de um grupo: o mesmo conjunto de caminhos dá a mesma chave."""
    return hashlib.sha256("\n".join(sorted(paths)).encode()).hexdigest()


class _Components:
    """Os componentes conexos dos pares marcados (união e busca)."""

    def __init__(self, size: int) -> None:
        self._parent = list(range(size))

    def find(self, index: int) -> int:
        while self._parent[index] != index:
            self._parent[index] = self._parent[self._parent[index]]
            index = self._parent[index]
        return index

    def union(self, first: int, second: int) -> None:
        self._parent[self.find(first)] = self.find(second)


def _link_by_content(nodes: Sequence[MediaRecord], components: _Components) -> None:
    """Mesmo hash de conteúdo, mesmo grupo."""
    first_of_hash: dict[str, int] = {}
    for index, node in enumerate(nodes):
        components.union(first_of_hash.setdefault(node.content_hash, index), index)


class _PhotoIndex:
    """Os pHashes das fotos como matrizes, montados uma vez para quantas consultas vierem."""

    def __init__(self, nodes: Sequence[MediaRecord], inbox_count: int) -> None:
        self._inbox_count = inbox_count
        self._photos = [
            index for index, node in enumerate(nodes) if node.kind == "photo" and node.phash
        ]
        self._photo_hashes = _hash_array([nodes[index] for index in self._photos])
        self._photo_row = {index: row for row, index in enumerate(self._photos)}
        self._inbox_rows = [row for row, index in enumerate(self._photos) if index < inbox_count]
        self._inbox_hashes = self._photo_hashes[self._inbox_rows]

    def sources(self, indexes: Iterable[int]) -> list[int]:
        """Dos índices dados, os das fotos com pHash."""
        return [index for index in indexes if index in self._photo_row]

    def pairs(
        self, sources: Sequence[int], limit: int, *, after_only: bool = False
    ) -> Iterator[tuple[int, int]]:
        """Os pares (origem, vizinha) de fotos com pHash até o `limit`. A foto da entrada tem como
        vizinhas as fotos da entrada e da Biblioteca; a da Biblioteca, só as da entrada. Com
        `after_only`, a vizinha tem índice maior que a origem, e o par entre duas fotos da entrada
        sai uma vez só."""
        inbox = [index for index in sources if index < self._inbox_count]
        library = [index for index in sources if index >= self._inbox_count]
        inbox_candidates = [self._photos[row] for row in self._inbox_rows]
        for group, candidates, hashes in (
            (inbox, self._photos, self._photo_hashes),
            (library, inbox_candidates, self._inbox_hashes),
        ):
            if group and candidates:
                yield from self._near(group, candidates, hashes, limit, after_only)

    def _near(
        self,
        group: Sequence[int],
        candidates: Sequence[int],
        hashes: np.ndarray,
        limit: int,
        after_only: bool,
    ) -> Iterator[tuple[int, int]]:
        group_hashes = self._photo_hashes[[self._photo_row[index] for index in group]]
        block = _row_block(len(candidates))
        candidate_indexes = np.array(candidates)
        for start in range(0, len(group), block):
            chunk = group_hashes[start : start + block]
            # O XOR deixa 1 nos bits que diferem; contá-los dá a distância de Hamming.
            distances = np.bitwise_count(chunk[:, None] ^ hashes[None, :])
            near = distances <= limit
            if after_only:
                source_indexes = np.array(group[start : start + len(chunk)])
                near &= candidate_indexes[None, :] > source_indexes[:, None]
            for row, column in np.argwhere(near):
                source = group[start + int(row)]
                neighbour = candidates[int(column)]
                if source != neighbour:
                    yield source, neighbour


def _link_by_phash(
    nodes: Sequence[MediaRecord],
    inbox_count: int,
    limit: int,
    confirm: Confirm,
    components: _Components,
) -> None:
    """Cada foto da entrada se liga às fotos (da entrada e da Biblioteca) até o limite de pHash
    que a conferência das miniaturas aceita. Só a ligação entre componentes ainda separados
    precisa da conferência: o par dentro de um grupo já não muda o resultado."""
    photos = _PhotoIndex(nodes, inbox_count)
    inbox_sources = photos.sources(range(inbox_count))
    for first_index, second_index in photos.pairs(inbox_sources, limit, after_only=True):
        if components.find(first_index) != components.find(second_index) and confirm(
            nodes[first_index], nodes[second_index]
        ):
            components.union(first_index, second_index)


def _link_from_seeds(
    nodes: Sequence[MediaRecord],
    inbox_count: int,
    seeds: Collection[str],
    limit: int,
    confirm: Confirm,
    components: _Components,
) -> set[int]:
    """Liga só os componentes das sementes (caminhos), pelos mesmos pares que `_link_by_phash`:
    o resultado de cada componente é o da busca completa. Uma só busca em largura parte de todas
    as sementes; o par entre dois componentes ainda separados passa pela conferência, e o par
    recusado não é conferido de novo. Devolve os índices das mídias alcançadas."""
    by_content: dict[int, list[int]] = {}
    for index in range(len(nodes)):
        by_content.setdefault(components.find(index), []).append(index)
    content_of = {index: members for members in by_content.values() for index in members}
    index_of = {node.path: index for index, node in enumerate(nodes)}
    photos = _PhotoIndex(nodes, inbox_count)

    region: set[int] = set()
    frontier: list[int] = []
    for seed in seeds:
        start = index_of.get(seed)
        if start is not None and start not in region:
            region.update(content_of[start])
            frontier.extend(content_of[start])

    refused: set[tuple[int, int]] = set()
    while frontier:
        joined: list[int] = []
        for source, neighbour in photos.pairs(photos.sources(frontier), limit):
            if components.find(source) == components.find(neighbour):
                continue
            # A conferência recebe o par na ordem da busca completa: índice menor primeiro.
            pair = (min(source, neighbour), max(source, neighbour))
            if pair in refused:
                continue
            if not confirm(nodes[pair[0]], nodes[pair[1]]):
                refused.add(pair)
                continue
            components.union(source, neighbour)
            fresh = [index for index in content_of[neighbour] if index not in region]
            region.update(fresh)
            joined.extend(fresh)
        frontier = joined
    return region


def _reference_order(record: MediaRecord) -> tuple[int, int, float, str]:
    """A cópia que fica vem primeiro: maior resolução, maior arquivo, mais antiga, caminho."""
    return (-record.width * record.height, -record.size, record.captured, record.path)


def _choose_reference(
    members: Sequence[MediaRecord], key: str, chosen: Mapping[str, str]
) -> MediaRecord:
    """A da Biblioteca, quando o grupo tem uma; senão a escolha da pessoa, se ainda vale, ou a
    primeira pelo critério."""
    in_library = [record for record in members if record.item_id is None]
    if in_library:
        return min(in_library, key=_reference_order)
    in_inbox = {record.path: record for record in members}
    return in_inbox.get(chosen.get(key, ""), min(members, key=_reference_order))


def _describe(reference: MediaRecord, record: MediaRecord) -> tuple[str, int]:
    """O tipo e a distância de uma cópia em relação à referência."""
    if record.content_hash == reference.content_hash:
        return EXACT, 0
    if record.phash is None or reference.phash is None:
        return PERCEPTUAL, PHASH_BITS
    return PERCEPTUAL, hamming(record.phash, reference.phash)


def similarity_percent(kind: str, distance: int) -> int:
    """A semelhança com a referência: 100% só na exata; na perceptual, `100 * (1 - distância / 64)`
    arredondada para inteiro e limitada a 99%, porque o conteúdo difere."""
    if kind == EXACT:
        return 100
    return min(99, round(100 * (1 - distance / PHASH_BITS)))


def assemble_group(
    members: Sequence[MediaRecord],
    kept: frozenset[int],
    chosen: Mapping[str, str],
    max_similarity: int = 100,
) -> FoundGroup | None:
    """O grupo de um conjunto já ligado de mídias: a referência, o papel e a semelhança de cada
    uma. A mídia mais semelhante à referência que `max_similarity` (em %) fica fora do grupo.
    `None` quando nenhuma cópia da entrada pode sair."""
    key = group_key([record.path for record in members])
    reference = _choose_reference(members, key, chosen)
    found: list[GroupMember] = []
    for record in sorted(members, key=lambda record: record.path):
        if record is reference:
            continue
        kind, distance = _describe(reference, record)
        if similarity_percent(kind, distance) > max_similarity:
            continue
        protected = record.item_id is None or record.item_id in kept
        found.append(GroupMember(record, PROTECTED if protected else COPY, kind, distance))
    if all(member.role != COPY for member in found):
        return None
    return FoundGroup(key, (GroupMember(reference, REFERENCE, EXACT, 0), *found))


def connected_media(
    inbox: Sequence[MediaRecord],
    library: Sequence[MediaRecord],
    limit: int,
    confirm: Confirm,
    seeds: Collection[str] | None = None,
) -> list[list[MediaRecord]]:
    """Os componentes conexos (com 2 mídias ou mais) dos pares: conteúdo igual (exata) ou pHash
    até o `limit` com a conferência de `confirm` (perceptual). Com `seeds` (caminhos), saem só os
    componentes dessas mídias, idênticos aos da busca completa."""
    inbox = sorted(inbox, key=lambda record: record.path)
    library = sorted(library, key=lambda record: record.path)
    nodes = [*inbox, *library]
    components = _Components(len(nodes))
    _link_by_content(nodes, components)
    wanted: set[int] | None = None
    if seeds is None:
        _link_by_phash(nodes, len(inbox), limit, confirm, components)
    else:
        wanted = _link_from_seeds(nodes, len(inbox), seeds, limit, confirm, components)

    by_root: dict[int, list[MediaRecord]] = {}
    for index, node in enumerate(nodes):
        if wanted is None or index in wanted:
            by_root.setdefault(components.find(index), []).append(node)
    return [members for members in by_root.values() if len(members) >= 2]


def compute_groups(
    inbox: Sequence[MediaRecord],
    library: Sequence[MediaRecord],
    limit: int,
    confirm: Confirm,
    kept: frozenset[int] = frozenset(),
    chosen: Mapping[str, str] | None = None,
    max_similarity: int = 100,
) -> list[FoundGroup]:
    """Os grupos de cópias dos componentes de `connected_media`. O grupo só existe se tem ao menos
    uma cópia da entrada que pode sair: a da Biblioteca e a mídia mantida (`kept`, os ids dos
    itens) nunca saem. A referência é a da Biblioteca, quando há; senão a escolha da pessoa em
    `chosen` (chave do grupo para o caminho), se vale, ou a primeira pelo critério de resolução,
    tamanho e idade. Uma mídia mais semelhante à referência que `max_similarity` (em %) sai do
    grupo."""
    groups = _assemble_all(
        connected_media(inbox, library, limit, confirm), kept, chosen or {}, max_similarity
    )
    return sorted(groups, key=lambda group: group.members[0].record.path)


def _assemble_all(
    components: Sequence[Sequence[MediaRecord]],
    kept: frozenset[int],
    chosen: Mapping[str, str],
    max_similarity: int,
) -> list[FoundGroup]:
    found = (assemble_group(members, kept, chosen, max_similarity) for members in components)
    return [group for group in found if group is not None]


def _inbox_records(
    session: Session, inbox: str, item_ids: Sequence[int] | None = None
) -> list[MediaRecord]:
    prefix = os.path.join(os.path.normpath(inbox), "")
    filters = [] if item_ids is None else [InventoryItem.id.in_(item_ids)]
    rows = session.execute(
        select(
            InventoryItem.id,
            InventoryItem.path,
            InventoryItem.kind,
            InventoryItem.content_hash,
            InventoryItem.phash,
            InventoryItem.width,
            InventoryItem.height,
            InventoryItem.has_thumbnail,
            InventoryItem.size,
            InventoryItem.mtime_ns,
            InventoryItem.taken_at,
            InventoryItem.date_source,
        ).where(
            InventoryItem.path.startswith(prefix, autoescape=True),
            InventoryItem.missing.is_(False),
            InventoryItem.kind.in_(("photo", "video")),
            InventoryItem.content_hash.is_not(None),
            *filters,
        )
    )
    return [
        MediaRecord(
            item_id,
            path,
            kind,
            content_hash,
            phash,
            width or 0,
            height or 0,
            thumbnail_path(item_id) if has_thumbnail else None,
            size,
            # A data de captura gravada no arquivo (EXIF ou contêiner); sem ela, o mtime.
            taken_at.timestamp()
            if date_source in EMBEDDED_SOURCES and taken_at
            else mtime_ns / NANOSECONDS,
        )
        for (
            item_id,
            path,
            kind,
            content_hash,
            phash,
            width,
            height,
            has_thumbnail,
            size,
            mtime_ns,
            taken_at,
            date_source,
        ) in rows
        if content_hash is not None
    ]


def _library_records(session: Session, paths: frozenset[str] | None) -> list[MediaRecord]:
    """As mídias da Biblioteca no cache; com `paths`, só as que a última leitura dela encontrou."""
    rows = session.execute(
        select(
            LibraryHash.path,
            LibraryHash.kind,
            LibraryHash.content_hash,
            LibraryHash.phash,
            LibraryHash.width,
            LibraryHash.height,
            LibraryHash.size,
            LibraryHash.mtime_ns,
        ).where(LibraryHash.content_hash.is_not(None))
    )
    return [
        MediaRecord(
            None,
            path,
            kind,
            content_hash,
            phash,
            width or 0,
            height or 0,
            original_thumbnail_path(path, size, mtime_ns),
            size,
            mtime_ns / NANOSECONDS,
        )
        for path, kind, content_hash, phash, width, height, size, mtime_ns in rows
        if content_hash is not None and (paths is None or path in paths)
    ]


def has_library_cache(session: Session) -> bool:
    return (
        session.scalar(
            select(func.count())
            .select_from(LibraryHash)
            .where(LibraryHash.content_hash.is_not(None))
        )
        or 0
    ) > 0


def _kept_item_ids(session: Session) -> frozenset[int]:
    """Os itens mantidos cujo hash de conteúdo segue o da decisão."""
    return frozenset(
        session.scalars(
            select(KeptDuplicate.item_id)
            .join(InventoryItem, InventoryItem.id == KeptDuplicate.item_id)
            .where(InventoryItem.content_hash == KeptDuplicate.content_hash)
        )
    )


def refresh_groups(
    database: StateDatabase,
    inbox: str,
    limit: int,
    *,
    compare_library: bool,
    library_paths: frozenset[str] | None = None,
    comparer: ThumbnailComparer | None = None,
    max_similarity: int = 100,
) -> None:
    """Recalcula os grupos do zero e troca os da busca anterior numa transação só. Sem
    `compare_library` (banco do digiKam não configurado), a comparação é só dentro da entrada. Os
    hashes vêm do cache do inventário e da Biblioteca: nenhuma mídia é lida, e as miniaturas são as
    do cache. A referência que a pessoa escolheu segue valendo nos grupos que mantêm as mesmas
    cópias."""
    comparer = comparer or ThumbnailComparer()
    with database.session() as session:
        inbox_records = _inbox_records(session, inbox)
        library_records = _library_records(session, library_paths) if compare_library else []
        chosen = {
            key: path
            for key, path in session.execute(
                select(DuplicateReference.group_key, DuplicateReference.path)
            )
        }
        groups = compute_groups(
            inbox_records,
            library_records,
            limit,
            lambda first, second: comparer.confirms(first.thumbnail, second.thumbnail),
            _kept_item_ids(session),
            chosen,
            max_similarity,
        )
        session.execute(delete(DuplicateMember))
        session.execute(delete(DuplicateGroup))
        session.execute(delete(DuplicateRound))
        # A escolha de um grupo que deixou de existir com aquelas cópias sai junto.
        session.execute(
            delete(DuplicateReference).where(
                DuplicateReference.group_key.not_in([group.key for group in groups])
            )
        )
        for found in groups:
            _add_group(session, found)
        session.add(
            DuplicateRound(
                library_compared=compare_library,
                finished_at=utc_now(),
                phash_limit=limit,
                max_similarity=max_similarity,
            )
        )
        session.commit()


def rejoin_groups(
    database: StateDatabase,
    inbox: str,
    paths: Collection[str],
    limit: int,
    *,
    compare_library: bool,
    max_similarity: int = 100,
    comparer: ThumbnailComparer | None = None,
) -> None:
    """Devolve aos grupos as mídias de `paths` (que deixaram de ser mantidas ou voltaram à entrada),
    comparando só o componente delas com os hashes e as miniaturas do cache. O grupo que sai é o
    mesmo que `refresh_groups` marcaria, com a mesma referência escolhida; sem busca anterior,
    nada é marcado."""
    comparer = comparer or ThumbnailComparer()
    with database.session() as session:
        if session.scalars(select(DuplicateRound)).first() is None:
            return
        inbox_records = _inbox_records(session, inbox)
        present = {record.path for record in inbox_records}
        seeds = [path for path in paths if path in present]
        if not seeds:
            return
        library_records = _library_records(session, None) if compare_library else []
        chosen = {
            key: path
            for key, path in session.execute(
                select(DuplicateReference.group_key, DuplicateReference.path)
            )
        }
        components = connected_media(
            inbox_records,
            library_records,
            limit,
            lambda first, second: comparer.confirms(first.thumbnail, second.thumbnail),
            seeds,
        )
        found = _assemble_all(components, _kept_item_ids(session), chosen, max_similarity)

        # O grupo antigo que toca o componente é substituído por inteiro.
        paths = [record.path for part in components for record in part]
        old = session.execute(
            select(DuplicateGroup.id, DuplicateGroup.key).where(
                DuplicateGroup.id.in_(
                    select(DuplicateMember.group_id).where(DuplicateMember.path.in_(paths))
                )
            )
        ).all()
        old_ids = [group_id for group_id, _ in old]
        session.execute(delete(DuplicateMember).where(DuplicateMember.group_id.in_(old_ids)))
        session.execute(delete(DuplicateGroup).where(DuplicateGroup.id.in_(old_ids)))
        new_keys = {group.key for group in found}
        gone = [key for _, key in old if key not in new_keys]
        session.execute(delete(DuplicateReference).where(DuplicateReference.group_key.in_(gone)))
        for group in found:
            _add_group(session, group)
        session.commit()


def forget_kept_at(database: StateDatabase, path: str) -> bool:
    """Apaga a decisão de manter a mídia em `path`; diz se havia decisão."""
    with database.session() as session:
        item_id = session.scalar(select(InventoryItem.id).where(InventoryItem.path == path))
        if item_id is None:
            return False
        result = session.execute(delete(KeptDuplicate).where(KeptDuplicate.item_id == item_id))
        session.commit()
        return bool(cast(CursorResult[Any], result).rowcount)


def rejoin_returned(database: StateDatabase, paths: Collection[str]) -> None:
    """Devolve aos grupos as mídias que voltaram à entrada ou deixaram de ser mantidas, com a
    configuração e os hashes de agora. Sem pasta de entrada ou configuração legível, não há grupo
    a refazer."""
    try:
        config = load_config()
    except ConfigError:
        return
    inbox = config.paths.inbox.strip()
    if not inbox:
        return
    rejoin_groups(
        database,
        inbox,
        paths,
        config.duplicates.phash_limit,
        compare_library=library_compared(database, config),
        max_similarity=config.duplicates.max_similarity,
    )


def library_compared(database: StateDatabase, config: AppConfig) -> bool:
    """A busca compara com a Biblioteca quando há de onde listá-la (o banco do digiKam, ou a pasta
    sem ele) e o cache dela tem hashes."""
    with database.session() as session:
        return catalog_configured(config) and has_library_cache(session)


def _add_group(session: Session, found: FoundGroup) -> None:
    group = DuplicateGroup(key=found.key)
    session.add(group)
    session.flush()
    session.add_all(_members_of(group.id, found))


def _members_of(group_id: int, found: FoundGroup) -> list[DuplicateMember]:
    return [
        DuplicateMember(
            group_id=group_id,
            item_id=member.record.item_id,
            path=member.record.path,
            location=member.location,
            role=member.role,
            kind=member.kind,
            distance=member.distance,
        )
        for member in found.members
    ]


def prune_groups(session: Session) -> None:
    """O grupo sem nenhuma cópia que possa sair deixa de existir."""
    with_copy = select(DuplicateMember.group_id).where(DuplicateMember.role == COPY)
    orphans = select(DuplicateGroup.id).where(DuplicateGroup.id.not_in(with_copy))
    session.execute(delete(DuplicateMember).where(DuplicateMember.group_id.in_(orphans)))
    session.execute(delete(DuplicateGroup).where(DuplicateGroup.id.in_(orphans)))


class GroupNotFound(LookupError):
    """O grupo (as mesmas cópias) já não existe."""


class ReferenceNotAllowed(ValueError):
    """A mídia escolhida não pode ser a referência do grupo."""


def change_reference(
    database: StateDatabase, inbox: str, key: str, item_id: int, max_similarity: int
) -> None:
    """Troca a referência de um grupo sem Biblioteca por outra cópia da entrada, remonta o grupo
    com os dados do inventário e guarda a escolha, que vale enquanto o grupo tiver as mesmas
    cópias."""
    with database.session() as session:
        group = session.scalars(select(DuplicateGroup).where(DuplicateGroup.key == key)).first()
        if group is None:
            raise GroupNotFound(key)
        members = list(
            session.scalars(select(DuplicateMember).where(DuplicateMember.group_id == group.id))
        )
        if any(member.location == LIBRARY for member in members):
            raise ReferenceNotAllowed("A referência de um grupo com mídia da Biblioteca é a dela.")
        target = next((member for member in members if member.item_id == item_id), None)
        if target is None:
            raise ReferenceNotAllowed("A mídia não é uma cópia deste grupo na entrada.")
        records = _inbox_records(session, inbox, [m.item_id for m in members if m.item_id])
        found = assemble_group(records, _kept_item_ids(session), {key: target.path}, max_similarity)
        if found is None:
            raise ReferenceNotAllowed("Com esta referência o grupo ficaria sem cópia para tirar.")
        reference = session.scalars(
            select(DuplicateReference).where(DuplicateReference.group_key == key)
        ).first()
        if reference is None:
            session.add(DuplicateReference(group_key=key, path=target.path))
        else:
            reference.path = target.path
        session.execute(delete(DuplicateMember).where(DuplicateMember.group_id == group.id))
        session.add_all(_members_of(group.id, found))
        session.commit()


def marked_items() -> Select[int | None]:
    """Os itens das cópias marcadas (as que podem sair; a referência e as protegidas não entram),
    que a classificação deixa de fora."""
    return select(DuplicateMember.item_id).where(
        DuplicateMember.role == COPY, DuplicateMember.item_id.is_not(None)
    )


def summarize_duplicates(session: Session) -> DuplicateSummary | None:
    """`None` enquanto nenhuma busca completa marcou."""
    last_round = session.scalars(select(DuplicateRound)).first()
    if last_round is None:
        return None

    with_library = select(DuplicateMember.group_id).where(DuplicateMember.location == LIBRARY)

    def count_copies(*conditions: ColumnElement[bool]) -> int:
        return (
            session.scalar(
                select(func.count())
                .select_from(DuplicateMember)
                .where(DuplicateMember.role == COPY, *conditions)
            )
            or 0
        )

    unmarked = session.scalar(
        select(func.count())
        .select_from(InventoryItem)
        .where(
            InventoryItem.missing.is_(False),
            InventoryItem.kind.in_(("photo", "video")),
            InventoryItem.content_hash.is_not(None),
            InventoryItem.id.not_in(marked_items()),
        )
    )
    groups = session.scalar(
        select(func.count(func.distinct(DuplicateMember.group_id))).where(
            DuplicateMember.role == COPY
        )
    )
    return DuplicateSummary(
        groups=groups or 0,
        copies=count_copies(),
        exact_in_library=count_copies(
            DuplicateMember.kind == EXACT, DuplicateMember.group_id.in_(with_library)
        ),
        exact_in_inbox=count_copies(
            DuplicateMember.kind == EXACT, DuplicateMember.group_id.not_in(with_library)
        ),
        perceptual=count_copies(DuplicateMember.kind == PERCEPTUAL),
        new=unmarked or 0,
        library_compared=last_round.library_compared,
    )
