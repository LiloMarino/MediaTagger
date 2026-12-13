"""O sinal das fotos parecidas de um trabalho: o modelo de embedding pronto e o índice
atualizado, ou o motivo de o sinal faltar. O que falta nunca impede o resto do trabalho."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass

from ..digikam.db import MediaItem
from ..jobs import JobContext
from ..state import StateDatabase
from .embedder import EmbedderLoader, EmbeddingError, EmbeddingStopped, ImageEmbedder
from .index import SimilarIndex, labeled_photos, load_index, update_index

NOTE_PREFIX = "Fotos parecidas indisponíveis"
NOTE_SUFFIX = "O trabalho seguiu sem esse sinal."
NO_PHOTOS_REASON = "o acervo não tem foto com tag para comparar"


@dataclass(frozen=True)
class SimilarSignal:
    """O sinal de um trabalho: com `embedder` e `index` o voto das fotos parecidas vale; sem eles,
    `note` diz por quê. `stopped` marca a parada pedida antes de o índice terminar."""

    embedder: ImageEmbedder | None = None
    index: SimilarIndex | None = None
    note: str | None = None
    stopped: bool = False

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
        update = update_index(database, context, embedder, photos, suggestible)
    except EmbeddingStopped:
        return SimilarSignal(stopped=True)
    except EmbeddingError as error:
        note = missing_note(str(error))
        context.note(note)
        return SimilarSignal(note=note)
    if update.stopped:
        return SimilarSignal(stopped=True)
    index = load_index(database, embedder.model_name)
    if index.size == 0:
        note = missing_note(NO_PHOTOS_REASON)
        context.note(note)
        return SimilarSignal(note=note)
    return SimilarSignal(embedder=embedder, index=index)
