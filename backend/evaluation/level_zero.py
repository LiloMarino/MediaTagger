"""O corte do nível 0 que a classificação usa: sai da última rodada concluída do Medir acerto."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..similarity.level_zero import FALLBACK_CUTOFF, default_cutoff
from .models import EvalRun
from .report import level_zero_results
from .service import latest_job_status, load_rows


def automatic_cutoff(session: Session) -> float:
    """O menor corte que, na última rodada concluída, dá a precisão pedida com mídias resolvidas
    bastantes; sem rodada concluída, o corte de reserva."""
    for run in session.scalars(select(EvalRun).order_by(EvalRun.id.desc())):
        if latest_job_status(session, run.id) != "done":
            continue
        known = [
            row
            for row in load_rows(session, run.id)
            if not row.group.baseline
            and row.group.status == "done"
            and row.group.hidden_tag is None
        ]
        return default_cutoff(level_zero_results(known))
    return FALLBACK_CUTOFF
