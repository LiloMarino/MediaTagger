"""A fase "Duplicatas": marca, entre as mídias da entrada, as que repetem uma da Biblioteca ou
outra da própria entrada. Nada é movido nem apagado: o resultado são só as marcas."""

import os
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from pydantic import BaseModel
from sqlalchemy import ColumnElement, delete, func, select
from sqlalchemy.orm import Session

from ..state import StateDatabase, utc_now
from .models import DuplicateMark, DuplicateRound, InventoryItem, KeptDuplicate, LibraryHash

PHASE_DUPLICATES = "Duplicatas"
# Quantas comparações de pHash entram numa matriz de uma vez: poucos MB, mesmo com dezenas de
# milhares de fotos na Biblioteca.
MATRIX_CELLS = 4_000_000

LIBRARY = "library"
INBOX = "inbox"
EXACT = "exact"
PERCEPTUAL = "perceptual"


class DuplicateSummary(BaseModel):
    """As marcas da última rodada completa."""

    exact_in_library: int
    exact_in_inbox: int
    perceptual: int
    # Mídias da entrada com hash de conteúdo que não foram marcadas.
    new: int
    # A rodada comparou a entrada com a Biblioteca; sem o banco do digiKam, só a entrada entre si.
    library_compared: bool


@dataclass(frozen=True)
class MediaRecord:
    """Uma mídia (da entrada ou da Biblioteca) com a impressão digital que as marcas comparam."""

    # O id do item no inventário; `None` na Biblioteca.
    item_id: int | None
    path: str
    kind: str
    content_hash: str
    phash: str | None
    width: int
    height: int


@dataclass(frozen=True)
class Mark:
    item_id: int
    original_path: str
    original_location: str
    kind: str
    distance: int


def _hash_array(records: Sequence[MediaRecord]) -> np.ndarray:
    """Os pHashes (hex de 64 bits) como `uint64`, para comparar vários de uma vez."""
    return np.array([int(record.phash or "0", 16) for record in records], dtype=np.uint64)


def _row_block(columns: int) -> int:
    return max(1, MATRIX_CELLS // max(columns, 1))


def _nearest(
    candidates: np.ndarray, targets: np.ndarray, limit: int
) -> list[tuple[int, int] | None]:
    """Para cada candidato, o índice e a distância de Hamming do alvo mais próximo, se a
    distância não passa do limite. No empate, vale o primeiro alvo."""
    found: list[tuple[int, int] | None] = []
    if len(targets) == 0:
        return [None] * len(candidates)
    block = _row_block(len(targets))
    for start in range(0, len(candidates), block):
        chunk = candidates[start : start + block]
        # O XOR deixa 1 nos bits que diferem; contá-los dá a distância de Hamming.
        distances = np.bitwise_count(chunk[:, None] ^ targets[None, :])
        best = distances.argmin(axis=1)
        best_distance = distances[np.arange(len(chunk)), best]
        found.extend(
            (int(index), int(distance)) if distance <= limit else None
            for index, distance in zip(best, best_distance, strict=True)
        )
    return found


def _mark_perceptual_in_inbox(
    pool: Sequence[MediaRecord], limit: int, kept: frozenset[int]
) -> list[tuple[MediaRecord, MediaRecord, int]]:
    """Cada foto aponta para o vizinho (distância até o limite) de maior resolução; no empate, o
    primeiro na ordem de caminho. A foto sem vizinho à frente dela nessa ordem fica como
    original. A foto mantida (`kept`) entra no `pool` como possível original, mas não é marcada."""
    hashes = _hash_array(pool)
    order = sorted(range(len(pool)), key=lambda i: (-pool[i].width * pool[i].height, pool[i].path))
    rank = np.empty(len(pool), dtype=np.int64)
    rank[order] = np.arange(len(pool))

    pairs: list[tuple[MediaRecord, MediaRecord, int]] = []
    block = _row_block(len(pool))
    for start in range(0, len(pool), block):
        chunk = hashes[start : start + block]
        rows = np.arange(len(chunk))
        distances = np.bitwise_count(chunk[:, None] ^ hashes[None, :])
        near = distances <= limit
        near[rows, start + rows] = False
        # A foto mais bem colocada entre os vizinhos: o menor `rank` que sobrou na linha.
        best = np.where(near, rank[None, :], len(pool)).argmin(axis=1)
        for row, neighbor in zip(rows, best, strict=True):
            index = start + int(row)
            if (
                near[row, neighbor]
                and rank[neighbor] < rank[index]
                and pool[index].item_id not in kept
            ):
                pairs.append((pool[index], pool[int(neighbor)], int(distances[row, neighbor])))
    return pairs


def compute_marks(
    inbox: Sequence[MediaRecord],
    library: Sequence[MediaRecord],
    limit: int,
    kept: frozenset[int] = frozenset(),
) -> list[Mark]:
    """O original é sempre o da Biblioteca; dentro da entrada, o primeiro na ordem de caminho
    (exata) ou o de maior resolução (perceptual). As exatas vêm antes das perceptuais, e a
    perceptual só olha fotos que ainda não têm marca. A mídia mantida (`kept`, os ids dos itens)
    nunca é marcada e segue valendo como original de outra."""
    inbox = sorted(inbox, key=lambda record: record.path)
    library = sorted(library, key=lambda record: record.path)
    marks: dict[str, Mark] = {}

    def mark(record: MediaRecord, original: MediaRecord, location: str, kind: str, d: int) -> None:
        assert record.item_id is not None
        if record.item_id in kept:
            return
        marks[record.path] = Mark(record.item_id, original.path, location, kind, d)

    # Exata contra a Biblioteca: o mesmo hash de conteúdo.
    library_by_hash: dict[str, MediaRecord] = {}
    for original in library:
        library_by_hash.setdefault(original.content_hash, original)
    for record in inbox:
        if (original := library_by_hash.get(record.content_hash)) is not None:
            mark(record, original, LIBRARY, EXACT, 0)

    # Exata dentro da entrada: o primeiro do grupo fica como original.
    first_of_hash: dict[str, MediaRecord] = {}
    for record in inbox:
        if record.path in marks:
            continue
        original = first_of_hash.setdefault(record.content_hash, record)
        if original is not record:
            mark(record, original, INBOX, EXACT, 0)

    # Perceptual contra a Biblioteca: a foto da Biblioteca mais próxima.
    photos = [r for r in inbox if r.kind == "photo" and r.phash and r.path not in marks]
    library_photos = [r for r in library if r.kind == "photo" and r.phash]
    candidates = [r for r in photos if r.item_id not in kept]
    nearest = _nearest(_hash_array(candidates), _hash_array(library_photos), limit)
    for record, hit in zip(candidates, nearest, strict=True):
        if hit is not None:
            index, distance = hit
            mark(record, library_photos[index], LIBRARY, PERCEPTUAL, distance)

    # Perceptual dentro da entrada: só as fotos que seguem sem marca.
    pool = [record for record in photos if record.path not in marks]
    for record, original, distance in _mark_perceptual_in_inbox(pool, limit, kept):
        mark(record, original, INBOX, PERCEPTUAL, distance)
    return list(marks.values())


def _inbox_records(session: Session, inbox: str) -> list[MediaRecord]:
    prefix = os.path.join(os.path.normpath(inbox), "")
    rows = session.execute(
        select(
            InventoryItem.id,
            InventoryItem.path,
            InventoryItem.kind,
            InventoryItem.content_hash,
            InventoryItem.phash,
            InventoryItem.width,
            InventoryItem.height,
        ).where(
            InventoryItem.path.startswith(prefix, autoescape=True),
            InventoryItem.missing.is_(False),
            InventoryItem.kind.in_(("photo", "video")),
            InventoryItem.content_hash.is_not(None),
        )
    )
    return [
        MediaRecord(item_id, path, kind, content_hash, phash, width or 0, height or 0)
        for item_id, path, kind, content_hash, phash, width, height in rows
        if content_hash is not None
    ]


def _library_records(session: Session, paths: frozenset[str]) -> list[MediaRecord]:
    rows = session.execute(
        select(
            LibraryHash.path,
            LibraryHash.kind,
            LibraryHash.content_hash,
            LibraryHash.phash,
            LibraryHash.width,
            LibraryHash.height,
        ).where(LibraryHash.content_hash.is_not(None))
    )
    return [
        MediaRecord(None, path, kind, content_hash, phash, width or 0, height or 0)
        for path, kind, content_hash, phash, width, height in rows
        if content_hash is not None and path in paths
    ]


def _kept_item_ids(session: Session) -> frozenset[int]:
    """Os itens mantidos cujo hash de conteúdo segue o da decisão."""
    return frozenset(
        session.scalars(
            select(KeptDuplicate.item_id)
            .join(InventoryItem, InventoryItem.id == KeptDuplicate.item_id)
            .where(InventoryItem.content_hash == KeptDuplicate.content_hash)
        )
    )


def refresh_marks(
    database: StateDatabase, inbox: str, library_paths: frozenset[str] | None, limit: int
) -> None:
    """Recalcula as marcas do zero e troca as da rodada anterior numa transação só. Sem
    `library_paths` (banco do digiKam não configurado), a comparação é só dentro da entrada."""
    with database.session() as session:
        inbox_records = _inbox_records(session, inbox)
        library_records = [] if library_paths is None else _library_records(session, library_paths)
        marks = compute_marks(inbox_records, library_records, limit, _kept_item_ids(session))
        session.execute(delete(DuplicateMark))
        session.execute(delete(DuplicateRound))
        session.add_all(
            DuplicateMark(
                item_id=item.item_id,
                original_path=item.original_path,
                original_location=item.original_location,
                kind=item.kind,
                distance=item.distance,
            )
            for item in marks
        )
        session.add(
            DuplicateRound(library_compared=library_paths is not None, finished_at=utc_now())
        )
        session.commit()


def summarize_duplicates(session: Session) -> DuplicateSummary | None:
    """`None` enquanto nenhuma rodada completa marcou."""
    last_round = session.scalars(select(DuplicateRound)).first()
    if last_round is None:
        return None

    def count_marks(*conditions: ColumnElement[bool]) -> int:
        return (
            session.scalar(select(func.count()).select_from(DuplicateMark).where(*conditions)) or 0
        )

    unmarked = session.scalar(
        select(func.count())
        .select_from(InventoryItem)
        .where(
            InventoryItem.missing.is_(False),
            InventoryItem.kind.in_(("photo", "video")),
            InventoryItem.content_hash.is_not(None),
            InventoryItem.id.not_in(select(DuplicateMark.item_id)),
        )
    )
    return DuplicateSummary(
        exact_in_library=count_marks(
            DuplicateMark.kind == EXACT, DuplicateMark.original_location == LIBRARY
        ),
        exact_in_inbox=count_marks(
            DuplicateMark.kind == EXACT, DuplicateMark.original_location == INBOX
        ),
        perceptual=count_marks(DuplicateMark.kind == PERCEPTUAL),
        new=unmarked or 0,
        library_compared=last_round.library_compared,
    )
