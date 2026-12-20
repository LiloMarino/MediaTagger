"""O índice que aprende com a Revisão (D13): o vetor que a classificação calculou para cada mídia
da entrada fica guardado, e a foto aprovada vira uma linha `review` do índice com a tag aprovada.
Só o aprovado é referência: a sugestão que ninguém revisou não entra."""

import time
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np
from sqlalchemy import ColumnElement, delete, select
from sqlalchemy.orm import Session

from ..inventory.models import InventoryItem
from ..state import StateDatabase
from .embedder import EMBEDDING_MODEL
from .index import CHUNK, ORIGIN_REVIEW, excluded_tags
from .models import ItemVector, PhotoVector


@dataclass(frozen=True)
class ItemEmbedding:
    """O vetor de uma mídia da entrada e o arquivo de que ele saiu."""

    item_id: int
    size: int
    mtime_ns: int
    vector: np.ndarray


def _chunks(values: Sequence[int]) -> list[Sequence[int]]:
    return [values[start : start + CHUNK] for start in range(0, len(values), CHUNK)]


def save_item_vectors(session: Session, model: str, embeddings: Iterable[ItemEmbedding]) -> None:
    """Guarda o vetor de cada mídia, no lugar do que havia dela."""
    for embedding in embeddings:
        row = session.scalar(select(ItemVector).where(ItemVector.item_id == embedding.item_id))
        if row is None:
            row = ItemVector(item_id=embedding.item_id)
            session.add(row)
        row.size, row.mtime_ns, row.model = embedding.size, embedding.mtime_ns, model
        row.vector = np.asarray(embedding.vector, dtype=np.float32).tobytes()


def _current_vectors(*conditions: ColumnElement[bool]) -> tuple[ColumnElement[bool], ...]:
    """O vetor vale quando é do modelo de agora e o arquivo continua o de quando ele saiu."""
    return (
        ItemVector.model == EMBEDDING_MODEL,
        ItemVector.size == InventoryItem.size,
        ItemVector.mtime_ns == InventoryItem.mtime_ns,
        *conditions,
    )


def current_vector_marks(
    session: Session, *conditions: ColumnElement[bool]
) -> list[tuple[int, int, int]]:
    """O item, o tamanho e o mtime de cada vetor válido das mídias que passam em `conditions`: a
    marca barata (sem o vetor) de quando o conjunto mudou."""
    rows = session.execute(
        select(ItemVector.item_id, ItemVector.size, ItemVector.mtime_ns)
        .join(InventoryItem, InventoryItem.id == ItemVector.item_id)
        .where(*_current_vectors(*conditions))
        .order_by(ItemVector.item_id)
    )
    return [(item_id, size, mtime_ns) for item_id, size, mtime_ns in rows]


def load_current_vectors(
    session: Session, *conditions: ColumnElement[bool]
) -> dict[int, np.ndarray]:
    """O vetor válido de cada mídia que passa em `conditions`; a mídia sem vetor válido não
    aparece."""
    rows = session.execute(
        select(ItemVector.item_id, ItemVector.vector)
        .join(InventoryItem, InventoryItem.id == ItemVector.item_id)
        .where(*_current_vectors(*conditions))
    )
    return {item_id: np.frombuffer(blob, dtype=np.float32) for item_id, blob in rows}


def learn(
    session: Session, approved: Mapping[int, Sequence[str]], forgotten: Collection[int]
) -> None:
    """Deixa o índice como a Revisão está: cada mídia de `approved` (item -> tags aprovadas) tem a
    linha `review` com essas tags, e as de `forgotten` não têm linha nenhuma. A linha leva toda tag
    aprovada, a nova inclusive, menos as que a árvore do digiKam conhece e o modelo não sugere
    (pessoa, ramo interno); fica de fora a mídia aprovada que não é foto (o vídeo tem vetor, mas o
    índice é de fotos), sem nenhuma tag restante, sem vetor guardado, com o vetor de outro modelo
    ou cujo arquivo mudou depois do vetor. Quem chama confirma a sessão."""
    revision = time.time_ns()
    excluded = excluded_tags(session)
    for chunk in _chunks(list(forgotten)):
        session.execute(
            delete(PhotoVector).where(
                PhotoVector.item_id.in_(chunk), PhotoVector.origin == ORIGIN_REVIEW
            )
        )
    if not approved:
        return
    for chunk in _chunks(list(approved)):
        items = {
            item.id: item
            for item in session.scalars(select(InventoryItem).where(InventoryItem.id.in_(chunk)))
        }
        vectors = {
            row.item_id: row
            for row in session.scalars(select(ItemVector).where(ItemVector.item_id.in_(chunk)))
        }
        rows = {
            row.item_id: row
            for row in session.scalars(
                select(PhotoVector).where(
                    PhotoVector.item_id.in_(chunk), PhotoVector.origin == ORIGIN_REVIEW
                )
            )
        }
        for item_id in chunk:
            item, stored = items.get(item_id), vectors.get(item_id)
            tags = [tag for tag in approved[item_id] if tag not in excluded]
            valid = (
                item is not None
                and item.kind == "photo"
                and bool(tags)
                and stored is not None
                and stored.model == EMBEDDING_MODEL
                and stored.size == item.size
                and stored.mtime_ns == item.mtime_ns
            )
            if not valid:
                if item_id in rows:
                    session.delete(rows[item_id])
                continue
            assert item is not None and stored is not None
            row = rows.get(item_id)
            if row is None or row.path != item.path:
                occupant = session.scalar(select(PhotoVector).where(PhotoVector.path == item.path))
                # O caminho que o índice já tem de outra linha segue como está.
                if occupant is not None and occupant is not row:
                    continue
            if row is None:
                row = PhotoVector(path=item.path, origin=ORIGIN_REVIEW, item_id=item_id)
                session.add(row)
            row.path = item.path
            row.size, row.mtime_ns, row.model = stored.size, stored.mtime_ns, stored.model
            row.vector = stored.vector
            row.tags = tags
            row.taken_at = item.taken_at
            row.revision = revision


def follow_move(database: StateDatabase, item_id: int, path: str) -> None:
    """A mídia aprovada que entrou na Biblioteca segue com a linha `review` no caminho novo, com o
    mesmo vetor."""
    with database.session() as session:
        row = session.scalar(
            select(PhotoVector).where(
                PhotoVector.item_id == item_id, PhotoVector.origin == ORIGIN_REVIEW
            )
        )
        if row is None or row.path == path:
            return
        # O caminho novo pode já estar no índice, vindo da Biblioteca: a linha da Biblioteca fica.
        taken = session.scalar(select(PhotoVector.id).where(PhotoVector.path == path))
        if taken is not None:
            session.delete(row)
        else:
            row.path = path
            row.revision = time.time_ns()
        session.commit()


def forget(database: StateDatabase, item_id: int) -> None:
    """A mídia que saiu do fluxo (foi para a lixeira) deixa o índice."""
    with database.session() as session:
        session.execute(
            delete(PhotoVector).where(
                PhotoVector.item_id == item_id, PhotoVector.origin == ORIGIN_REVIEW
            )
        )
        session.commit()
