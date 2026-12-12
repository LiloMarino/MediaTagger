"""Os grupos pelo tempo (D5): a mesma regra monta os grupos da entrada e os da Biblioteca."""

import hashlib
from collections.abc import Callable, Iterable, Sequence
from datetime import datetime, timedelta

# O maior intervalo entre duas mídias seguidas do mesmo grupo. Medido na Biblioteca (D5), dar ao
# grupo a tag mais comum entre as mídias dele acerta quase o mesmo de 15 minutos a 12 horas de
# intervalo; 3 horas fica no meio dessa faixa.
GROUP_GAP = timedelta(hours=3)


def split_by_gap[T](
    entries: Sequence[T],
    taken_at: Callable[[T], datetime | None],
    gap: timedelta = GROUP_GAP,
) -> list[list[T]]:
    """Em ordem de tempo, um intervalo maior que `gap` entre duas mídias seguidas abre outro grupo
    (o intervalo exatamente igual a `gap` ainda é o mesmo). A mídia sem data forma um grupo de uma,
    depois dos grupos com data; datas iguais ficam na ordem de `entries`."""
    dated = [entry for entry in entries if taken_at(entry) is not None]
    undated = [entry for entry in entries if taken_at(entry) is None]
    groups: list[list[T]] = []
    previous: datetime | None = None
    for entry in sorted(dated, key=lambda entry: taken_at(entry) or datetime.min):
        moment = taken_at(entry)
        assert moment is not None
        if groups and previous is not None and moment - previous <= gap:
            groups[-1].append(entry)
        else:
            groups.append([entry])
        previous = moment
    groups.extend([entry] for entry in undated)
    return groups


def group_signature(members: Iterable[tuple[int, str]]) -> str:
    """Identifica os membros e o conteúdo de cada um, na ordem do grupo: com a mesma assinatura, a
    resposta guardada continua valendo."""
    pairs = "\n".join(f"{item_id}:{content_hash}" for item_id, content_hash in members)
    return hashlib.sha256(pairs.encode()).hexdigest()
