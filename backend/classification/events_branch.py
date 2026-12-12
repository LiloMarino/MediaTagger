"""O ramo de eventos deduzido da Biblioteca (D5): o ramo cujas tags têm as mídias concentradas em
poucos dias."""

from collections.abc import Collection, Iterable
from datetime import date

from pydantic import BaseModel

from ..digikam.db import DigikamLibrary, MediaItem

# Um ramo só é candidato com ao menos este tanto de tags em uso: uma tag sozinha não diz se o ramo
# organiza eventos.
MIN_USED_TAGS = 2


class BranchScore(BaseModel):
    """Um ramo de primeiro nível e quão concentradas estão as mídias das tags dele."""

    branch: str
    # As tags abaixo do ramo que têm mídia com data, e a soma das mídias delas.
    tags: int
    media: int
    # A média, entre as tags do ramo, de mídias por dia distinto: quanto maior, mais as mídias de
    # cada tag se juntam em poucos dias, como num evento.
    media_per_day: float


def score_branches(
    items: Iterable[MediaItem], suggestible_paths: Collection[str]
) -> list[BranchScore]:
    """Os ramos candidatos, o de mais mídias por dia primeiro. Cada tag sugerível abaixo de um ramo
    de primeiro nível vale pelo quociente das mídias dela pelos dias distintos em que elas foram
    tiradas; o ramo vale pela média desses quocientes. A mídia sem data fica de fora."""
    media_by_tag: dict[str, int] = {}
    days_by_tag: dict[str, set[date]] = {}
    for item in items:
        if item.taken_at is None:
            continue
        for tag in item.tags:
            if tag in suggestible_paths and "/" in tag:
                media_by_tag[tag] = media_by_tag.get(tag, 0) + 1
                days_by_tag.setdefault(tag, set()).add(item.taken_at.date())

    ratios: dict[str, list[float]] = {}
    media: dict[str, int] = {}
    for tag, count in media_by_tag.items():
        branch = tag.split("/", 1)[0]
        ratios.setdefault(branch, []).append(count / len(days_by_tag[tag]))
        media[branch] = media.get(branch, 0) + count
    scores = [
        BranchScore(
            branch=branch,
            tags=len(values),
            media=media[branch],
            media_per_day=sum(values) / len(values),
        )
        for branch, values in ratios.items()
        if len(values) >= MIN_USED_TAGS
    ]
    scores.sort(key=lambda score: (-score.media_per_day, -score.media, score.branch))
    return scores


def effective_branch(
    confirmed: str | None, scores: list[BranchScore], tree_paths: Collection[str]
) -> str | None:
    """O ramo que vale: o confirmado por quem usa, enquanto existir na árvore; sem ele, o
    deduzido."""
    chosen = (confirmed or "").strip()
    if chosen and chosen in tree_paths:
        return chosen
    return scores[0].branch if scores else None


class EventsBranchInfo(BaseModel):
    """O ramo de eventos: o confirmado por quem usa, o deduzido da Biblioteca e o que vale."""

    # O ramo salvo na Configuração; nulo enquanto ninguém confirmou.
    confirmed: str | None
    # O ramo de mais mídias por dia; nulo sem candidato.
    deduced: str | None
    # O que o calendário usa: o confirmado, enquanto existir na árvore; senão o deduzido.
    effective: str | None
    # Os ramos candidatos, do mais concentrado em poucos dias ao menos.
    candidates: list[BranchScore]
    # Todas as tags que organizam filhas: de onde quem usa escolhe o ramo a confirmar.
    branches: list[str]


def deduce_events_branch(confirmed: str | None, library: DigikamLibrary) -> EventsBranchInfo:
    suggestible = {tag.path for tag in library.suggestible_tags}
    scores = score_branches(library.items, suggestible)
    return EventsBranchInfo(
        confirmed=confirmed or None,
        deduced=scores[0].branch if scores else None,
        effective=effective_branch(confirmed, scores, {tag.path for tag in library.tags}),
        candidates=scores,
        branches=sorted(tag.path for tag in library.branch_tags),
    )
