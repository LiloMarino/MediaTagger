"""Amostra estratificada: algumas fotos de cada tag, para as raras não sumirem."""

import random
from collections.abc import Sequence
from dataclasses import dataclass

from .models import ItemGroup

# Quantas fotos cada estrato recebe, no mínimo, quando a amostra comporta.
STRATUM_MINIMUM = 5
# O estrato do grupo só pessoas não é uma tag; o nome só precisa ser estável no desempate.
PEOPLE_ONLY_STRATUM = "\0people_only"


@dataclass(frozen=True)
class Candidate:
    """Uma foto visível, com o arquivo no disco, que pode entrar na rodada."""

    image_id: int
    group: ItemGroup
    # As tags sugeríveis da foto; vazio no grupo só pessoas.
    tags: tuple[str, ...]


def _strata(candidates: Sequence[Candidate]) -> dict[str, list[Candidate]]:
    """Cada tag em uso no grupo principal é um estrato, e o grupo só pessoas é mais um."""
    strata: dict[str, list[Candidate]] = {}
    for candidate in candidates:
        if candidate.group == "people_only":
            strata.setdefault(PEOPLE_ONLY_STRATUM, []).append(candidate)
        else:
            for tag in candidate.tags:
                strata.setdefault(tag, []).append(candidate)
    return strata


def _per_stratum_minimum(size: int, strata_count: int) -> int:
    """O mínimo cai de 5 até 1 até a amostra comportar todos os estratos."""
    minimum = STRATUM_MINIMUM
    while minimum > 1 and minimum * strata_count > size:
        minimum -= 1
    return minimum


def draw_sample(candidates: Sequence[Candidate], size: int, seed: int) -> list[Candidate]:
    """Sorteia até `size` fotos. A mesma semente sobre os mesmos candidatos dá a mesma amostra."""
    rng = random.Random(seed)
    ordered = sorted(candidates, key=lambda candidate: candidate.image_id)
    strata = _strata(ordered)
    # Do estrato mais raro para o mais comum: o raro escolhe primeiro entre poucas fotos.
    rarest_first = sorted(strata, key=lambda name: (len(strata[name]), name))

    chosen: dict[int, Candidate] = {}

    def in_stratum(name: str) -> int:
        return sum(1 for candidate in strata[name] if candidate.image_id in chosen)

    def draw_from(name: str, count: int) -> None:
        # Uma foto sorteada conta para todas as tags dela.
        pool = [c for c in strata[name] if c.image_id not in chosen]
        for candidate in rng.sample(pool, min(count, len(pool))):
            chosen[candidate.image_id] = candidate

    if size < len(strata):
        # Nem uma foto por estrato cabe: entram uma por estrato, dos mais raros, até completar.
        for name in rarest_first:
            if len(chosen) >= size:
                break
            if in_stratum(name) == 0:
                draw_from(name, 1)
    else:
        minimum = _per_stratum_minimum(size, len(strata))
        for name in rarest_first:
            wanted = min(minimum, len(strata[name]))
            draw_from(name, max(0, wanted - in_stratum(name)))

        # O resto vem do grupo principal, e as tags comuns aparecem na proporção do acervo.
        main_pool = [c for c in ordered if c.group == "main" and c.image_id not in chosen]
        for candidate in rng.sample(main_pool, min(size - len(chosen), len(main_pool))):
            chosen[candidate.image_id] = candidate

    # A ordem embaralhada faz uma rodada parada no meio ainda representar o acervo todo.
    result = list(chosen.values())
    rng.shuffle(result)
    return result
