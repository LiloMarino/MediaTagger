"""Os grupos da Biblioteca e o sorteio da amostra."""

import random
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Sequence, Set
from datetime import datetime, timedelta

from ..classification.grouping import split_by_gap
from ..digikam.db import DigikamLibrary, MediaItem
from ..similarity.index import labeled_photos

LibraryGroup = tuple[MediaItem, ...]

# Uma mídia a até este tempo do grupo conta como o mesmo evento, não como outro do acervo.
UNSEEN_WINDOW = timedelta(days=2)

# Onde cada tag está no acervo: a mídia e o momento dela (nulo quando o banco não tem a data).
TagMoments = dict[str, list[tuple[int, datetime | None]]]


def library_groups(library: DigikamLibrary, suggestible: Collection[str]) -> list[LibraryGroup]:
    """Os grupos pelo tempo (a mesma regra da entrada) das fotos visíveis com o arquivo no disco e
    ao menos uma tag sugerível."""
    candidates = labeled_photos(library.items, suggestible)
    return [tuple(group) for group in split_by_gap(candidates, lambda item: item.taken_at)]


def draw_groups(groups: Sequence[LibraryGroup], size: int, seed: int) -> list[LibraryGroup]:
    """Sorteia até `size` grupos. A mesma semente sobre os mesmos grupos dá a mesma amostra."""
    ordered = sorted(groups, key=lambda group: group[0].id)
    return random.Random(seed).sample(ordered, min(size, len(ordered)))


def approved_positions(starts: Sequence[datetime | None]) -> set[int]:
    """As posições da metade que a simulação de aprovações dá como revisada: a primeira metade dos
    grupos em ordem de tempo, o sem data por último. A mesma amostra dá sempre as mesmas
    posições, e as posições seguem a ordem do sorteio."""
    order = sorted(
        range(len(starts)),
        key=lambda position: (starts[position] is None, starts[position] or datetime.min, position),
    )
    return set(order[: len(starts) // 2])


def index_tag_moments(items: Iterable[MediaItem], tags: Set[str]) -> TagMoments:
    """As mídias de cada uma das `tags`, com o momento delas."""
    moments: TagMoments = defaultdict(list)
    for item in items:
        for tag in tags & set(item.tags):
            moments[tag].append((item.id, item.taken_at))
    return moments


def unseen_event_tag(group: LibraryGroup, moments: TagMoments, suggestible: Set[str]) -> str | None:
    """A tag mais comum do grupo quando ela só aparece fora dele em mídias a até 2 dias dele, ou
    em nenhuma: o evento é inédito, nada do acervo ensina a tag. A tag mais comum fica com a mais
    funda no empate. A lista do modelo nunca fica sem tag: com uma tag só, nada é inédito."""
    if len(suggestible) < 2 or group[0].taken_at is None or group[-1].taken_at is None:
        return None
    counts = Counter(tag for item in group for tag in suggestible & set(item.tags))
    if not counts:
        return None
    top = max(counts, key=lambda tag: (counts[tag], tag.count("/"), tag))
    near_from, near_to = group[0].taken_at - UNSEEN_WINDOW, group[-1].taken_at + UNSEEN_WINDOW
    members = {item.id for item in group}
    for item_id, taken_at in moments.get(top, ()):
        if item_id in members:
            continue
        if taken_at is None or not near_from <= taken_at <= near_to:
            return None
    return top
