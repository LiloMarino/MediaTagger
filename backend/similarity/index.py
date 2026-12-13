"""O índice de fotos parecidas (D13): os vetores da Biblioteca com tag sugerível, atualizados de
forma incremental, os das fotos aprovadas na Revisão, e a busca dos vizinhos mais próximos por
força bruta em numpy."""

from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..digikam.db import MediaItem
from ..jobs import JobContext
from ..media import MediaError
from ..state import StateDatabase
from .embedder import EmbeddingError, ImageEmbedder
from .models import ExcludedTag, PhotoVector, VectorOrigin

PHASE_INDEX = "Indexando as fotos do acervo"

ORIGIN_LIBRARY: VectorOrigin = "library"
ORIGIN_REVIEW: VectorOrigin = "review"

# Quantas vizinhas de cada foto votam.
SIMILAR_NEIGHBORS = 10
# Quantas linhas uma cláusula `IN` leva por vez.
CHUNK = 500
# De quantas fotos em quantas o índice grava: uma parada perde no máximo este tanto.
COMMIT_EVERY = 20


def labeled_photos(items: Iterable[MediaItem], suggestible: Collection[str]) -> list[MediaItem]:
    """As fotos visíveis com o arquivo no disco e ao menos uma tag sugerível, em ordem de id: o
    universo do índice e dos grupos da Biblioteca."""
    return sorted(
        (
            item
            for item in items
            if item.kind == "photo"
            and any(tag in suggestible for tag in item.tags)
            and item.path.is_file()
        ),
        key=lambda item: item.id,
    )


@dataclass(frozen=True)
class IndexUpdate:
    """O que a atualização do índice fez."""

    # As fotos no índice ao fim, as recalculadas e as que não abriram.
    size: int
    computed: int
    skipped: int
    # A parada chegou antes de o índice terminar.
    stopped: bool = False


def _chunks(values: list[int]) -> list[list[int]]:
    return [values[start : start + CHUNK] for start in range(0, len(values), CHUNK)]


def _become_library(row: PhotoVector) -> None:
    """A linha passa a ser da Biblioteca: o digiKam já lista a foto."""
    row.origin = ORIGIN_LIBRARY
    row.item_id = None


def _library_rows(rows: dict[str, PhotoVector]) -> int:
    return sum(1 for row in rows.values() if row.origin == ORIGIN_LIBRARY)


def _tags_of(item: MediaItem, suggestible: Collection[str]) -> list[str]:
    return sorted({tag for tag in item.tags if tag in suggestible})


def save_excluded_tags(session: Session, excluded: Collection[str]) -> None:
    """Deixa gravado o conjunto de tags que o modelo não sugere, no lugar do que havia."""
    wanted = set(excluded)
    stored = set(session.scalars(select(ExcludedTag.tag)))
    if stored - wanted:
        session.execute(delete(ExcludedTag).where(ExcludedTag.tag.in_(stored - wanted)))
    session.add_all(ExcludedTag(tag=tag) for tag in wanted - stored)


def excluded_tags(session: Session) -> set[str]:
    """As tags que o modelo não sugere, como a última atualização do índice as gravou; vazio
    enquanto nenhum índice foi montado."""
    return set(session.scalars(select(ExcludedTag.tag)))


def update_index(
    database: StateDatabase,
    context: JobContext,
    embedder: ImageEmbedder,
    photos: Sequence[MediaItem],
    suggestible: Collection[str],
    excluded: Collection[str] = (),
) -> IndexUpdate:
    """Deixa no índice as `photos` de agora: a foto nova ou mudada (caminho, tamanho ou mtime) é
    recalculada, a que saiu do acervo sai do índice, e as tags e a data de todas seguem as do
    digiKam. A foto que não abre fica de fora. `EmbeddingError` quando o modelo falha.

    A linha `review` (foto aprovada na Revisão) é de outro dono: só sai quando o arquivo some, e
    vira linha da Biblioteca, com o vetor que já tem, quando o digiKam passa a listar o mesmo
    caminho. As tags `excluded` (as da árvore que o modelo não sugere) ficam gravadas no estado:
    é o que a Revisão consulta para não levar pessoa nem ramo interno ao índice."""
    wanted = {str(item.path): item for item in photos}
    to_compute: list[tuple[MediaItem, int, int]] = []
    with database.session() as session:
        save_excluded_tags(session, excluded)
        rows = {row.path: row for row in session.scalars(select(PhotoVector))}
        gone = [
            row.id
            for path, row in rows.items()
            if path not in wanted and (row.origin == ORIGIN_LIBRARY or not Path(path).is_file())
        ]
        for chunk in _chunks(gone):
            session.execute(delete(PhotoVector).where(PhotoVector.id.in_(chunk)))
        skipped = 0
        for path, item in wanted.items():
            try:
                stat = item.path.stat()
            except OSError:
                skipped += 1
                continue
            row = rows.get(path)
            if (
                row is not None
                and row.model == embedder.model_name
                and row.size == stat.st_size
                and row.mtime_ns == stat.st_mtime_ns
            ):
                row.tags = _tags_of(item, suggestible)
                row.taken_at = item.taken_at
                _become_library(row)
            else:
                to_compute.append((item, stat.st_size, stat.st_mtime_ns))
        session.commit()

    computed = 0
    if to_compute:
        context.begin_phase(PHASE_INDEX, done=0, total=len(to_compute))
    with database.session() as session:
        rows = {row.path: row for row in session.scalars(select(PhotoVector))}
        for position, (item, size, mtime_ns) in enumerate(to_compute, start=1):
            if context.stop_requested:
                session.commit()
                return IndexUpdate(_library_rows(rows) - skipped, computed, skipped, stopped=True)
            try:
                vector = embedder.embed(item.path)
            except MediaError:
                skipped += 1
                rows.pop(str(item.path), None)
                continue
            except EmbeddingError:
                session.commit()
                raise
            row = rows.get(str(item.path))
            if row is None:
                row = PhotoVector(path=str(item.path))
                session.add(row)
                rows[row.path] = row
            row.size, row.mtime_ns = size, mtime_ns
            row.model = embedder.model_name
            row.vector = np.asarray(vector, dtype=np.float32).tobytes()
            row.tags = _tags_of(item, suggestible)
            row.taken_at = item.taken_at
            _become_library(row)
            computed += 1
            if position % COMMIT_EVERY == 0:
                session.commit()
                context.advance(position)
        session.commit()
        context.advance(len(to_compute))
    return IndexUpdate(len(wanted) - skipped, computed, skipped)


@dataclass(frozen=True)
class Votes:
    """O voto das vizinhas de um grupo: cada vizinha vota nas tags dela com o peso do cosseno."""

    # O peso e o número de vizinhas por tag, e o total de vizinhas e de peso.
    weights: dict[str, float] = field(default_factory=dict)
    counts: dict[str, int] = field(default_factory=dict)
    neighbors: int = 0
    total_weight: float = 0.0

    def share(self, tag: str) -> float:
        """A parcela do voto da tag: o peso das vizinhas que a têm sobre o peso de todas."""
        return self.weights.get(tag, 0.0) / self.total_weight if self.total_weight else 0.0

    def top(
        self, count: int, *, skip: Collection[str] = (), only: Collection[str] | None = None
    ) -> list[str]:
        """As `count` tags mais votadas, a de mais peso primeiro; com `only`, só as dessa lista."""
        ranked = sorted(
            (tag for tag in self.weights if tag not in skip and (only is None or tag in only)),
            key=lambda tag: (-self.weights[tag], tag),
        )
        return ranked[:count]


@dataclass(frozen=True)
class SimilarIndex:
    """O índice em memória: uma matriz de vetores normalizados e, para cada linha, o caminho, as
    tags e a data."""

    paths: tuple[str, ...]
    vectors: np.ndarray
    tags: tuple[tuple[str, ...], ...]
    taken_at: np.ndarray

    @property
    def size(self) -> int:
        return len(self.paths)

    def vectors_of(self, paths: Iterable[str]) -> list[np.ndarray]:
        """Os vetores dos caminhos que estão no índice."""
        rows = {path: row for row, path in enumerate(self.paths)}
        return [self.vectors[rows[path]] for path in paths if path in rows]

    def vote(
        self,
        queries: Sequence[np.ndarray],
        *,
        exclude_paths: Collection[str] = (),
        exclude_span: tuple[datetime, datetime] | None = None,
        window: timedelta = timedelta(0),
    ) -> Votes:
        """Para cada vetor de `queries`, as vizinhas mais próximas votam nas tags delas. Ficam de
        fora do voto as fotos de `exclude_paths` e as tiradas a até `window` do intervalo
        `exclude_span`."""
        if not queries or self.size == 0:
            return Votes()
        allowed = np.ones(self.size, dtype=bool)
        if exclude_paths:
            excluded = set(exclude_paths)
            allowed &= np.array([path not in excluded for path in self.paths])
        if exclude_span is not None:
            start = np.datetime64(exclude_span[0] - window, "us")
            end = np.datetime64(exclude_span[1] + window, "us")
            allowed &= ~((self.taken_at >= start) & (self.taken_at <= end))
        rows = np.flatnonzero(allowed)
        if rows.size == 0:
            return Votes()
        similarities = self.vectors[rows] @ np.stack(queries).T
        count = min(SIMILAR_NEIGHBORS, rows.size)
        weights: defaultdict[str, float] = defaultdict(float)
        counts: Counter[str] = Counter()
        neighbors = 0
        total_weight = 0.0
        for column in similarities.T:
            nearest = np.argpartition(-column, count - 1)[:count]
            for position in nearest:
                weight = float(column[position])
                if weight <= 0:
                    continue
                neighbors += 1
                total_weight += weight
                for tag in self.tags[rows[position]]:
                    weights[tag] += weight
                    counts[tag] += 1
        return Votes(dict(weights), dict(counts), neighbors, total_weight)


def load_index(database: StateDatabase, model_name: str) -> SimilarIndex:
    """O índice gravado para o modelo `model_name`."""
    with database.session() as session:
        rows = session.scalars(
            select(PhotoVector).where(PhotoVector.model == model_name).order_by(PhotoVector.id)
        ).all()
        paths = tuple(row.path for row in rows)
        tags = tuple(tuple(row.tags) for row in rows)
        taken = np.array(
            [
                np.datetime64(row.taken_at, "us") if row.taken_at else np.datetime64("NaT", "us")
                for row in rows
            ],
            dtype="datetime64[us]",
        )
        vectors = (
            np.stack([np.frombuffer(row.vector, dtype=np.float32) for row in rows])
            if rows
            else np.zeros((0, 0), dtype=np.float32)
        )
    return SimilarIndex(paths, vectors, tags, taken)


def index_marker(database: StateDatabase, model_name: str) -> tuple[int, int]:
    """A marca barata do índice gravado: quantas linhas ele tem e o maior contador de mudanças.
    Uma aprovação ou uma retirada muda a marca; a cópia em memória com outra marca está velha."""
    with database.session() as session:
        count, revision = session.execute(
            select(func.count(), func.coalesce(func.max(PhotoVector.revision), 0)).where(
                PhotoVector.model == model_name
            )
        ).one()
    return count, revision
