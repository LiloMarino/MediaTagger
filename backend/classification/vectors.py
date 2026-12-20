"""O vetor de imagem de toda a entrada (D14): a primeira fase do trabalho de classificação calcula o
que falta e grava cada vetor assim que ele sai."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from sqlalchemy import or_, select

from ..inventory.models import InventoryItem
from ..inventory.video import spread_frames
from ..jobs import JobContext
from ..media import MediaError
from ..similarity.embedder import EMBEDDING_MODEL, EmbeddingError, ImageEmbedder, normalize
from ..similarity.learning import ItemEmbedding, save_item_vectors
from ..similarity.models import ItemVector
from ..state import StateDatabase
from .batch import eligible_photos

PHASE_VECTORS = "Calculando os vetores"
# O vídeo vira a média dos vetores deste tanto de quadros, espalhados pela duração.
VIDEO_VECTOR_FRAMES = 3


@dataclass(frozen=True)
class PendingMedia:
    item_id: int
    path: str
    kind: str
    duration_seconds: float | None
    size: int
    mtime_ns: int


def pending_vectors(database: StateDatabase) -> list[PendingMedia]:
    """As mídias elegíveis sem vetor válido: sem vetor, de outro modelo ou de outra versão do
    arquivo (tamanho ou mtime diferentes)."""
    with database.session() as session:
        rows = session.execute(
            select(
                InventoryItem.id,
                InventoryItem.path,
                InventoryItem.kind,
                InventoryItem.duration_seconds,
                InventoryItem.size,
                InventoryItem.mtime_ns,
            )
            .outerjoin(ItemVector, ItemVector.item_id == InventoryItem.id)
            .where(
                *eligible_photos(),
                or_(
                    ItemVector.id.is_(None),
                    ItemVector.model != EMBEDDING_MODEL,
                    ItemVector.size != InventoryItem.size,
                    ItemVector.mtime_ns != InventoryItem.mtime_ns,
                ),
            )
            .order_by(InventoryItem.id)
        )
        return [PendingMedia(*row) for row in rows]


def media_vector(embedder: ImageEmbedder, media: PendingMedia) -> np.ndarray | None:
    """O vetor da foto, ou a média normalizada dos vetores dos quadros do vídeo; `None` quando a
    mídia não abre (do vídeo, quando nenhum quadro sai)."""
    if media.kind != "video":
        try:
            return embedder.embed(Path(media.path))
        except MediaError:
            return None
    try:
        frames = spread_frames(Path(media.path), media.duration_seconds or 0.0, VIDEO_VECTOR_FRAMES)
    except MediaError:
        return None
    vectors: list[np.ndarray] = []
    for frame in frames:
        if frame is None:
            continue
        try:
            vectors.append(embedder.embed(frame))
        except MediaError:
            continue
    if not vectors:
        return None
    return normalize(np.mean(vectors, axis=0))


def compute_vectors(context: JobContext, database: StateDatabase, embedder: ImageEmbedder) -> bool:
    """Calcula e grava o vetor de cada mídia que falta, um por vez. A mídia que não abre segue sem
    vetor, no grupo pelo tempo dela; o modelo de embedding que falha encerra a fase com um aviso.
    Devolve `False` quando a parada foi pedida."""
    pending = pending_vectors(database)
    if not pending:
        return True
    context.begin_phase(PHASE_VECTORS, done=0, total=len(pending))
    for position, media in enumerate(pending, start=1):
        if context.stop_requested:
            return False
        try:
            vector = media_vector(embedder, media)
        except EmbeddingError as error:
            context.note(
                f"Vetores das imagens indisponíveis: {error} "
                "As mídias sem vetor seguem nos grupos pelo tempo."
            )
            return True
        if vector is not None:
            with database.session() as session:
                save_item_vectors(
                    session,
                    embedder.model_name,
                    [ItemEmbedding(media.item_id, media.size, media.mtime_ns, vector)],
                )
                session.commit()
        context.advance(position)
    return True
