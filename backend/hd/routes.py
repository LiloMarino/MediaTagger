"""Rotas do inventário do HD, sob `/api/hd`. O HD só é lido: nenhuma rota daqui muda arquivo."""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from ..api import get_database, get_jobs, load_config_or_400
from ..jobs import JobInfo, JobRunner, Prepared
from ..state import StateDatabase
from .service import PHASE_HD, HdFailures, HdSummary, list_failures, make_work, plan_hd, summarize

router = APIRouter(prefix="/api/hd", generate_unique_id_function=lambda route: route.name)

Jobs = Annotated[JobRunner, Depends(get_jobs)]
Database = Annotated[StateDatabase, Depends(get_database)]

FAILURES_LIMIT = 200


@router.post("/run")
def start_hd_inventory(jobs: Jobs, database: Database) -> JobInfo:
    """Percorre a pasta do HD e começa a registrá-la em segundo plano. Um inventário do HD que já
    espera na fila é o mesmo pedido."""

    # O percurso do HD é o de quando o inventário começa, não o de quando foi pedido.
    def prepare() -> Prepared:
        config = load_config_or_400()
        source = config.hd.source.strip()
        if not source:
            raise HTTPException(status_code=400, detail="Escolha a pasta do HD na tela Entrada.")
        if not Path(source).is_dir():
            raise HTTPException(status_code=400, detail="A pasta do HD não existe.")
        with database.session() as session:
            plan = plan_hd(session, source, config.hd.excluded)
        return Prepared(
            total=plan.total,
            done=plan.done,
            work=make_work(database, plan, config),
            phase=PHASE_HD,
        )

    return jobs.submit("hd_inventory", prepare, dedupe_key="hd")


@router.get("/summary")
def get_hd_summary(jobs: Jobs, database: Database) -> HdSummary:
    # O inventário que já terminou deixa a contagem final: o estado do trabalho é lido antes dela.
    job = jobs.current()
    source = load_config_or_400().hd.source
    with database.session() as session:
        return summarize(session, source, running=job is not None and job.kind == "hd_inventory")


@router.get("/failures")
def list_hd_failures(database: Database) -> HdFailures:
    """As pastas e os arquivos da pasta do HD que não abriram, com o motivo."""
    source = load_config_or_400().hd.source
    with database.session() as session:
        return list_failures(session, source, FAILURES_LIMIT)
