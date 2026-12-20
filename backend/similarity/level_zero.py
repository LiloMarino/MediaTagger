"""O nível 0 da classificação (D14): quando as fotos parecidas concordam numa tag, o grupo a recebe
sem o modelo de visão. A regra de "resolvido por um corte" mora aqui, e a classificação (que aplica
o corte) e o Medir acerto (que mede cada corte) usam a mesma."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import cast

import numpy as np

from .index import SimilarIndex, Votes

# A tag líder fica com o grupo quando a parcela dela é ao menos o corte e passa da segunda em ao
# menos esta margem.
MARGIN = 0.2
# Os cortes medidos no Medir acerto: de 0,50 a 0,95, de 0,05 em 0,05.
CUTOFFS = tuple(round(0.5 + 0.05 * step, 2) for step in range(10))
# O corte quando nenhuma medição serve: sem rodada concluída, ou sem corte que chegue à precisão.
FALLBACK_CUTOFF = 0.8
# O corte padrão é o menor da grade que dá esta precisão, com ao menos `MIN_RESOLVED` mídias
# resolvidas na amostra.
TARGET_PRECISION = 0.95
MIN_RESOLVED = 30
# Quantos vetores de consulta votam por vez: a matriz de semelhanças fica limitada.
QUERY_CHUNK = 128
# A parcela do voto é guardada com este número de casas, no grupo da classificação e no da
# avaliação.
SHARE_DIGITS = 3

# A tag e a parcela do voto dela, da maior parcela para a menor.
RankedShares = Sequence[tuple[str, float]]


def ranked_shares(votes: Votes, count: int = 2) -> list[tuple[str, float]]:
    """As `count` tags mais votadas e a parcela de cada uma."""
    return [(tag, round(votes.share(tag), SHARE_DIGITS)) for tag in votes.top(count)]


def ranked_shares_of(candidates: Sequence[Mapping[str, object]]) -> list[tuple[str, float]]:
    """As duas maiores parcelas entre os candidatos gravados; o candidato sem parcela (o do
    calendário) não votou."""
    voted = [
        (str(candidate["tag"]), float(cast(float, candidate["share"])))
        for candidate in candidates
        if candidate.get("share") is not None
    ]
    return sorted(voted, key=lambda pair: -pair[1])[:2]


def resolved_tag(ranked: RankedShares, cutoff: float) -> str | None:
    """A tag que o corte resolve: a líder, quando a parcela dela chega ao corte e a margem sobre a
    segunda chega a `MARGIN`; sem tag que sirva, `None`."""
    if not ranked:
        return None
    tag, leader = ranked[0]
    runner_up = ranked[1][1] if len(ranked) > 1 else 0.0
    if leader < cutoff or round(leader - runner_up, SHARE_DIGITS) < MARGIN:
        return None
    return tag


def vote_all(index: SimilarIndex, queries: Sequence[np.ndarray]) -> Votes:
    """O voto de todos os vetores do grupo, consultados em lotes e somados."""
    weights: dict[str, float] = {}
    counts: dict[str, int] = {}
    neighbors = 0
    total_weight = 0.0
    for start in range(0, len(queries), QUERY_CHUNK):
        votes = index.vote(queries[start : start + QUERY_CHUNK])
        for tag, weight in votes.weights.items():
            weights[tag] = weights.get(tag, 0.0) + weight
        for tag, count in votes.counts.items():
            counts[tag] = counts.get(tag, 0) + count
        neighbors += votes.neighbors
        total_weight += votes.total_weight
    return Votes(weights, counts, neighbors, total_weight)


@dataclass(frozen=True)
class CutoffResult:
    """O que um corte faz na amostra: as mídias avaliadas, as que ele resolve e as resolvidas com a
    tag certa."""

    cutoff: float
    evaluated: int
    resolved: int
    correct: int


def default_cutoff(results: Sequence[CutoffResult]) -> float:
    """O menor corte cuja precisão chega a `TARGET_PRECISION` com ao menos `MIN_RESOLVED` mídias
    resolvidas; sem nenhum, `FALLBACK_CUTOFF`."""
    for result in sorted(results, key=lambda result: result.cutoff):
        if result.resolved >= MIN_RESOLVED and result.correct / result.resolved >= TARGET_PRECISION:
            return result.cutoff
    return FALLBACK_CUTOFF
