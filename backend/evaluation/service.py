"""Criar, rodar e resumir as rodadas da avaliação."""

import secrets
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import cast

import httpx
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import llm
from ..config import AppConfig
from ..digikam.db import DigikamLibrary
from ..jobs import Job, JobContext, JobStatus, Work
from ..media import MediaError, prepare_image
from ..state import StateDatabase, utc_now
from .models import EvalItem, EvalRun
from .report import Report, compute_report
from .sampling import Candidate, draw_sample

DEFAULT_SAMPLE_SIZE = 200
SEED_LIMIT = 2**31


class NoCandidatesError(Exception):
    """O acervo não tem foto com tag sugerível (nem só de pessoa) no disco."""


class RunInfo(BaseModel):
    """Uma rodada em uma linha: o que a explica e o resultado em poucos números."""

    id: int
    created_at: datetime
    base_url: str
    model: str
    prompt: str
    max_side: int
    requested_size: int
    seed: int
    status: JobStatus
    # Itens já processados (com resposta, falha ou arquivo sumido) e o total sorteado.
    processed: int
    total: int
    # Fotos do grupo principal que o modelo acertou inteiras, de quantas foram contadas.
    correct: int
    counted: int


class RunReport(BaseModel):
    run: RunInfo
    report: Report


def candidates_from_library(library: DigikamLibrary) -> tuple[list[Candidate], dict[int, Path]]:
    """As fotos visíveis com o arquivo no disco, em dois grupos: o principal (ao menos uma tag
    sugerível) e o só pessoas (nenhuma sugerível e ao menos uma de pessoa). Foto sem tag, ou só
    com tag interna, fica de fora."""
    suggestible = {tag.path for tag in library.suggestible_tags}
    people = {tag.path for tag in library.person_tags}
    candidates: list[Candidate] = []
    paths: dict[int, Path] = {}
    for item in library.items:
        if item.kind != "photo":
            continue
        true_tags = tuple(tag for tag in item.tags if tag in suggestible)
        if true_tags:
            candidate = Candidate(item.id, "main", true_tags)
        elif any(tag in people for tag in item.tags):
            candidate = Candidate(item.id, "people_only", ())
        else:
            continue
        if item.path.is_file():
            candidates.append(candidate)
            paths[item.id] = item.path
    return candidates, paths


def create_run(
    session: Session,
    config: AppConfig,
    library: DigikamLibrary,
    size: int,
    *,
    model: str,
    seed: int | None = None,
) -> EvalRun:
    """Sorteia a amostra e grava a rodada com tudo o que a explica e a retoma."""
    candidates, paths = candidates_from_library(library)
    seed = secrets.randbelow(SEED_LIMIT) if seed is None else seed
    sample = draw_sample(candidates, size, seed)
    if not sample:
        raise NoCandidatesError("O acervo não tem foto com tag sugerível no disco.")

    run = EvalRun(
        created_at=utc_now(),
        base_url=config.model.base_url,
        model=model,
        prompt=config.model.prompt,
        max_side=config.model.max_side,
        tag_paths=[tag.path for tag in library.suggestible_tags],
        requested_size=size,
        seed=seed,
    )
    session.add(run)
    session.flush()
    session.add_all(
        EvalItem(
            run_id=run.id,
            digikam_image_id=candidate.image_id,
            path=str(paths[candidate.image_id]),
            item_group=candidate.group,
            true_tags=list(candidate.tags),
            status="pending",
        )
        for candidate in sample
    )
    session.commit()
    return run


def pending_count(session: Session, run_id: int) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(EvalItem)
            .where(EvalItem.run_id == run_id, EvalItem.status == "pending")
        )
        or 0
    )


def item_total(session: Session, run_id: int) -> int:
    return (
        session.scalar(select(func.count()).select_from(EvalItem).where(EvalItem.run_id == run_id))
        or 0
    )


@dataclass(frozen=True)
class _RunSettings:
    """O que a rodada guardou: a retomada usa estes valores, não os da configuração de agora."""

    base_url: str
    model: str
    prompt: str
    max_side: int
    tag_paths: list[str]


def _process_item(
    database: StateDatabase,
    item_id: int,
    settings: _RunSettings,
    timeout: float,
    transport: httpx.BaseTransport | None,
) -> None:
    with database.session() as session:
        item = session.get(EvalItem, item_id)
        if item is None:
            return
        path = Path(item.path)
        if not path.is_file():
            item.status = "missing"
        else:
            try:
                image_jpeg = prepare_image(path, settings.max_side)
            except MediaError as error:
                item.status = "failed"
                item.failure_reason = str(error)
            else:
                # O modelo recebe só a imagem e a lista de tags: as tags verdadeiras ficam de fora.
                result = llm.classify_image(
                    settings.base_url,
                    model=settings.model,
                    prompt=settings.prompt,
                    tag_paths=settings.tag_paths,
                    image_jpeg=image_jpeg,
                    timeout=timeout,
                    transport=transport,
                )
                item.seconds = result.seconds
                outcome = result.outcome
                if outcome.kind == "suggestion":
                    item.status = "done"
                    item.suggested_tags = outcome.tags
                    item.description = outcome.description
                else:
                    item.status = "failed"
                    item.failure_reason = outcome.reason
                    item.raw_text = outcome.raw_text
        # O resultado vai para o banco assim que sai: uma parada ou uma queda perde no máximo
        # a foto em curso.
        session.commit()


def make_work(
    database: StateDatabase,
    run_id: int,
    *,
    timeout: float,
    transport: httpx.BaseTransport | None,
) -> Work:
    """O trabalho que processa os itens pendentes da rodada, na ordem do sorteio."""

    def work(context: JobContext) -> None:
        with database.session() as session:
            run = session.get(EvalRun, run_id)
            if run is None:
                return
            settings = _RunSettings(
                run.base_url, run.model, run.prompt, run.max_side, list(run.tag_paths)
            )
            pending = list(
                session.scalars(
                    select(EvalItem.id)
                    .where(EvalItem.run_id == run_id, EvalItem.status == "pending")
                    .order_by(EvalItem.id)
                )
            )
            done = item_total(session, run_id) - len(pending)
        for item_id in pending:
            # A parada vale depois da foto em curso.
            if context.stop_requested:
                return
            _process_item(database, item_id, settings, timeout, transport)
            done += 1
            context.advance(done)

    return work


def _latest_job_status(session: Session, run_id: int) -> JobStatus:
    job = session.scalars(
        select(Job)
        .where(Job.kind == "evaluation", Job.subject_id == run_id)
        .order_by(Job.id.desc())
    ).first()
    # Uma rodada sem trabalho (criada e não iniciada) pode ser retomada como uma parada.
    return "stopped" if job is None else cast(JobStatus, job.status)


def _run_status(session: Session, run_id: int, *, queued: bool) -> JobStatus:
    """O estado da rodada: a que espera na fila é `queued`, a menos que já esteja rodando."""
    status = _latest_job_status(session, run_id)
    return "queued" if queued and status != "running" else status


def load_items(session: Session, run_id: int) -> list[EvalItem]:
    return list(
        session.scalars(select(EvalItem).where(EvalItem.run_id == run_id).order_by(EvalItem.id))
    )


def summarize(
    session: Session, run: EvalRun, *, inbox_photos: int | None = None, queued: bool = False
) -> RunReport:
    items = load_items(session, run.id)
    report = compute_report(items, inbox_photos=inbox_photos)
    info = RunInfo(
        id=run.id,
        created_at=run.created_at,
        base_url=run.base_url,
        model=run.model,
        prompt=run.prompt,
        max_side=run.max_side,
        requested_size=run.requested_size,
        seed=run.seed,
        status=_run_status(session, run.id, queued=queued),
        processed=sum(1 for item in items if item.status != "pending"),
        total=len(items),
        correct=report.groups.correct,
        counted=report.groups.total,
    )
    return RunReport(run=info, report=report)
