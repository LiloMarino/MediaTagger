"""O sinal das fotos parecidas de um trabalho: o modelo de embedding pronto e o índice
atualizado, ou o motivo de o sinal faltar. O que falta nunca impede o resto do trabalho."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass

from ..digikam.db import MediaItem
from ..jobs import JobContext
from ..state import StateDatabase
from .embedder import EmbedderLoader, EmbeddingError, EmbeddingStopped, ImageEmbedder
from .index import SimilarIndex, index_marker, labeled_photos, load_index, update_index

NOTE_PREFIX = "Fotos parecidas indisponíveis"
NOTE_SUFFIX = "O trabalho seguiu sem esse sinal."
NO_PHOTOS_REASON = "o acervo não tem foto com tag para comparar"


class IndexCache:
    """O índice em memória e a marca do banco de quando ele foi lido: a leitura só se repete
    quando a Revisão aprovou ou retirou alguma foto desde então."""

    def __init__(
        self,
        database: StateDatabase,
        model_name: str,
        index: SimilarIndex,
        marker: tuple[int, int],
    ) -> None:
        self._database = database
        self._model_name = model_name
        self._index = index
        self._marker = marker

    def current(self) -> SimilarIndex:
        marker = index_marker(self._database, self._model_name)
        if marker != self._marker:
            self._marker = marker
            self._index = load_index(self._database, self._model_name)
        return self._index


@dataclass(frozen=True)
class SimilarSignal:
    """O sinal de um trabalho: com `embedder` e `index` o voto das fotos parecidas vale; sem eles,
    `note` diz por quê. `stopped` marca a parada pedida antes de o índice terminar. O `cache`
    entrega o índice de cada momento: o lote que roda enquanto a Revisão aprova vê as aprovações."""

    embedder: ImageEmbedder | None = None
    index: SimilarIndex | None = None
    note: str | None = None
    stopped: bool = False
    cache: IndexCache | None = None

    def current_index(self) -> SimilarIndex | None:
        """O índice de agora; o do começo do trabalho quando não há cache."""
        return self.index if self.cache is None else self.cache.current()

    @property
    def photos(self) -> int | None:
        """Quantas fotos o índice tinha; nulo quando o sinal faltou."""
        return None if self.index is None else self.index.size


def missing_note(reason: str) -> str:
    return f"{NOTE_PREFIX}: {reason}. {NOTE_SUFFIX}"


def prepare_signal(
    context: JobContext,
    database: StateDatabase,
    loader: EmbedderLoader,
    items: Sequence[MediaItem],
    suggestible: Collection[str],
    excluded: Collection[str] = (),
) -> SimilarSignal:
    """As fases do sinal, na ordem: baixar o modelo (quando falta) e atualizar o índice com as
    fotos da Biblioteca. A falha de qualquer fase vira `note`, gravada no trabalho."""
    photos = labeled_photos(items, suggestible)
    if not photos:
        note = missing_note(NO_PHOTOS_REASON)
        context.note(note)
        return SimilarSignal(note=note)
    try:
        embedder = loader.load(context)
        update = update_index(database, context, embedder, photos, suggestible, excluded)
    except EmbeddingStopped:
        return SimilarSignal(stopped=True)
    except EmbeddingError as error:
        note = missing_note(str(error))
        context.note(note)
        return SimilarSignal(note=note)
    if update.stopped:
        return SimilarSignal(stopped=True)
    marker = index_marker(database, embedder.model_name)
    index = load_index(database, embedder.model_name)
    if index.size == 0:
        note = missing_note(NO_PHOTOS_REASON)
        context.note(note)
        return SimilarSignal(note=note)
    cache = IndexCache(database, embedder.model_name, index, marker)
    return SimilarSignal(embedder=embedder, index=index, cache=cache)
