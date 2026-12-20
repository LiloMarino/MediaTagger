"""Medida do corte do agrupamento pela imagem sobre as mídias da última rodada da avaliação."""

from collections.abc import Mapping, Sequence

import numpy as np
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..classification.grouping import GROUP_IMAGE_CUTOFF, split_by_image
from ..similarity.embedder import EMBEDDING_MODEL
from ..similarity.index import load_index
from ..state import StateDatabase
from .models import EvalItem, EvalRun
from .report import GroupRows, Rate, ceiling_hits
from .service import load_rows

# Os cortes medidos; o corte padrão do agrupamento sempre está entre eles.
CUTOFFS = (0.15, 0.20, GROUP_IMAGE_CUTOFF, 0.30, 0.35)

NO_RUN_REASON = "Ainda não há rodada de Medir acerto: rode uma para medir os cortes."
NO_VECTORS_REASON = (
    "A Biblioteca ainda não tem os vetores das imagens: ative as fotos parecidas e deixe o "
    "índice ser calculado, e então meça de novo."
)


class CutoffRow(BaseModel):
    """O resultado de um corte; `cutoff` nulo é o agrupamento só pelo tempo."""

    cutoff: float | None
    # O corte que o agrupamento usa de verdade.
    is_default: bool
    # As mídias que recebem a tag mais comum do próprio grupo, de todas as medidas.
    ceiling: Rate
    groups: int


class GroupingCutoffs(BaseModel):
    run_id: int | None
    # As mídias medidas e quantas delas têm o vetor da Biblioteca.
    media: int
    with_vector: int
    rows: list[CutoffRow]
    # Preenchido quando não há o que medir.
    reason: str | None = None


def measure_row(
    groups: Sequence[GroupRows], vectors: Mapping[str, np.ndarray], cutoff: float | None
) -> CutoffRow:
    """Divide cada grupo de tempo pela mesma função do agrupamento da entrada e soma o teto dos
    pedaços."""
    hits = media = pieces = 0
    for row in groups:
        if cutoff is None:
            parts: list[list[EvalItem]] = [list(row.items)]
        else:
            parts = split_by_image(row.items, lambda item: vectors.get(item.path), cutoff)
        for part in parts:
            hits += ceiling_hits(part)
            media += len(part)
            pieces += 1
    return CutoffRow(
        cutoff=cutoff,
        is_default=cutoff == GROUP_IMAGE_CUTOFF,
        ceiling=Rate(hits=hits, total=media),
        groups=pieces,
    )


def measure_cutoffs(session: Session, database: StateDatabase) -> GroupingCutoffs:
    """Mede cada corte nos grupos da última rodada, com os vetores da Biblioteca. Os grupos de
    evento inédito ficam de fora, como no teto do relatório."""
    run = session.scalar(select(EvalRun).order_by(EvalRun.id.desc()).limit(1))
    if run is None:
        return GroupingCutoffs(run_id=None, media=0, with_vector=0, rows=[], reason=NO_RUN_REASON)
    groups = [
        row
        for row in load_rows(session, run.id)
        if not row.group.baseline and row.group.hidden_tag is None
    ]
    media = sum(len(row.items) for row in groups)
    index = load_index(database, EMBEDDING_MODEL)
    vectors = {path: index.vectors[position] for position, path in enumerate(index.paths)}
    with_vector = sum(1 for row in groups for item in row.items if item.path in vectors)
    if with_vector == 0:
        return GroupingCutoffs(
            run_id=run.id, media=media, with_vector=0, rows=[], reason=NO_VECTORS_REASON
        )
    rows = [measure_row(groups, vectors, cutoff) for cutoff in (None, *CUTOFFS)]
    return GroupingCutoffs(run_id=run.id, media=media, with_vector=with_vector, rows=rows)
