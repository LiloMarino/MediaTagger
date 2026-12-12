"""Os grupos da Biblioteca e o sorteio da amostra."""

import random
from collections.abc import Collection, Sequence

from ..classification.grouping import split_by_gap
from ..digikam.db import DigikamLibrary, MediaItem

LibraryGroup = tuple[MediaItem, ...]


def library_groups(library: DigikamLibrary, suggestible: Collection[str]) -> list[LibraryGroup]:
    """Os grupos pelo tempo (a mesma regra da entrada) das fotos visíveis com o arquivo no disco e
    ao menos uma tag sugerível."""
    candidates = sorted(
        (
            item
            for item in library.items
            if item.kind == "photo"
            and any(tag in suggestible for tag in item.tags)
            and item.path.is_file()
        ),
        key=lambda item: item.id,
    )
    return [tuple(group) for group in split_by_gap(candidates, lambda item: item.taken_at)]


def draw_groups(groups: Sequence[LibraryGroup], size: int, seed: int) -> list[LibraryGroup]:
    """Sorteia até `size` grupos. A mesma semente sobre os mesmos grupos dá a mesma amostra."""
    ordered = sorted(groups, key=lambda group: group[0].id)
    return random.Random(seed).sample(ordered, min(size, len(ordered)))
