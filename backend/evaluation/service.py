"""Criar, rodar e resumir as rodadas da avaliação (Medir acerto)."""

import secrets
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import cast

import httpx
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..classification.calendar import CalendarEntry, CalendarIndex
from ..classification.events_branch import deduce_events_branch
from ..classification.evidence import build_candidates, file_origin
from ..classification.group_call import (
    DEFAULT_OPTIONS,
    CallOptions,
    GroupRequest,
    ModelSettings,
    TagChoices,
    answer_attention,
    ask_group,
)
from ..classification.service import PHASE_CLASSIFY
from ..config import AppConfig
from ..digikam.db import DigikamLibrary
from ..jobs import Job, JobContext, JobStatus, Work
from ..llm import first_embedding_model
from ..similarity.embedder import EmbedderLoader
from ..similarity.index import SimilarIndex, Votes
from ..similarity.signal import SimilarSignal, prepare_signal
from ..state import StateDatabase, utc_now
from .models import EvalGroup, EvalItem, EvalRun
from .names import name_similarity
from .report import GroupRows, Report, compute_report
from .sampling import (
    UNSEEN_WINDOW,
    draw_groups,
    index_tag_moments,
    library_groups,
    unseen_event_tag,
)

DEFAULT_SAMPLE_SIZE = 200
SEED_LIMIT = 2**31


class NoCandidatesError(Exception):
    """O acervo não tem foto com tag sugerível no disco."""


class RunInfo(BaseModel):
    """Uma rodada em uma linha: o que a explica e o resultado em poucos números."""

    id: int
    created_at: datetime
    base_url: str
    model: str
    max_side: int
    # Quantos grupos foram pedidos no sorteio.
    requested_size: int
    seed: int
    mosaic_size: int
    use_calendar: bool
    events_branch: str | None
    # Se a rodada usou as fotos parecidas, quantas fotos o índice tinha e, quando o sinal faltou, o
    # motivo.
    similar_photos: bool
    index_photos: int | None
    similar_note: str | None
    status: JobStatus
    # Grupos já processados (com resposta ou falha) e o total sorteado.
    processed: int
    total: int
    # Mídias dos grupos com a lista inteira que receberiam uma tag da Biblioteca delas, de quantas
    # foram contadas.
    hits: int
    counted: int
    # As mídias que acertariam com a tag mais comum do grupo, sobre as mesmas contadas.
    ceiling_hits: int


class RunReport(BaseModel):
    run: RunInfo
    report: Report


def create_run(
    session: Session,
    config: AppConfig,
    library: DigikamLibrary,
    size: int,
    *,
    model: str,
    options: CallOptions = DEFAULT_OPTIONS,
    seed: int | None = None,
) -> EvalRun:
    """Sorteia os grupos de agora e grava a rodada com tudo o que a explica e a retoma: o
    calendário de cada grupo já sai sem o ano dele e sem a tag que o grupo esconde."""
    suggestible = [tag.path for tag in library.suggestible_tags]
    groups = library_groups(library, suggestible)
    seed = secrets.randbelow(SEED_LIMIT) if seed is None else seed
    sample = draw_groups(groups, size, seed)
    if not sample:
        raise NoCandidatesError("O acervo não tem foto com tag sugerível no disco.")

    branch = deduce_events_branch(config.classification.events_branch, library).effective
    calendar_index = CalendarIndex.build(library.items, branch)
    run = EvalRun(
        created_at=utc_now(),
        base_url=config.model.base_url,
        model=model,
        max_side=config.model.max_side,
        tag_paths=suggestible,
        branches=[tag.path for tag in library.branch_tags],
        requested_size=size,
        seed=seed,
        mosaic_size=options.mosaic_size,
        use_calendar=options.use_calendar,
        events_branch=branch,
        similar_photos=config.classification.similar_photos,
    )
    session.add(run)
    session.flush()
    known = set(suggestible)
    moments = index_tag_moments(library.items, known)
    for members in sample:
        starts_at, ends_at = members[0].taken_at, members[-1].taken_at
        hidden = unseen_event_tag(members, moments, known)
        group = EvalGroup(
            run_id=run.id,
            starts_at=starts_at,
            ends_at=ends_at,
            calendar=[
                entry.model_dump()
                for entry in calendar_index.for_span(starts_at, ends_at)
                if entry.tag != hidden
            ],
            hidden_tag=hidden,
            status="pending",
        )
        session.add(group)
        session.flush()
        session.add_all(
            EvalItem(
                group_id=group.id,
                digikam_image_id=item.id,
                path=str(item.path),
                true_tags=[tag for tag in item.tags if tag in known],
            )
            for item in members
        )
    session.commit()
    return run


@dataclass(frozen=True)
class Progress:
    """O que falta da rodada, em grupos e em mídias."""

    pending_groups: int
    pending_media: int
    total_media: int


def progress(session: Session, run_id: int) -> Progress:
    rows = session.execute(
        select(EvalGroup.status, func.count(EvalItem.id))
        .join(EvalItem, EvalItem.group_id == EvalGroup.id)
        .where(EvalGroup.run_id == run_id)
        .group_by(EvalGroup.id)
    ).all()
    pending = [count for status, count in rows if status == "pending"]
    return Progress(len(pending), sum(pending), sum(count for _, count in rows))


@dataclass(frozen=True)
class _RunSettings:
    """O que a rodada guardou: a retomada usa estes valores, não os da configuração de agora."""

    model: ModelSettings
    choices: TagChoices
    options: CallOptions
    # O índice das fotos parecidas (nulo sem o sinal) e a frequência de cada tag no acervo.
    index: SimilarIndex | None
    usage: Mapping[str, int]


@dataclass(frozen=True)
class EvalSource:
    """O que o sinal das fotos parecidas precisa para nascer: o carregador do modelo de embedding
    e a Biblioteca de agora."""

    loader: EmbedderLoader
    library: DigikamLibrary


def _embedding_model(
    database: StateDatabase,
    group_id: int,
    model: ModelSettings,
    transport: httpx.BaseTransport | None,
) -> str | None:
    """O modelo de embedding da rodada: o primeiro que o servidor lista, procurado quando o
    primeiro nome novo pede a medida e gravado na rodada, que o usa nas retomadas."""
    with database.session() as session:
        group = session.get(EvalGroup, group_id)
        assert group is not None
        run = session.get(EvalRun, group.run_id)
        assert run is not None
        if run.embedding_model is None:
            run.embedding_model = first_embedding_model(model.base_url, transport=transport)
            session.commit()
        return run.embedding_model


def _process_group(
    database: StateDatabase,
    group_id: int,
    settings: _RunSettings,
    transport: httpx.BaseTransport | None,
) -> None:
    with database.session() as session:
        group = session.get(EvalGroup, group_id)
        if group is None:
            return
        paths = [
            Path(path)
            for path in session.scalars(
                select(EvalItem.path).where(EvalItem.group_id == group_id).order_by(EvalItem.id)
            )
        ]
        hidden = group.hidden_tag
        starts_at, ends_at = group.starts_at, group.ends_at
        calendar = (
            [CalendarEntry.model_validate(entry) for entry in group.calendar]
            if settings.options.use_calendar
            else []
        )
    # O modelo recebe só as imagens, as datas, os candidatos e a lista de tags: as tags
    # verdadeiras ficam de fora, e a tag escondida do grupo inédito sai da lista.
    choices = TagChoices(
        [tag for tag in settings.choices.tag_paths if tag != hidden], settings.choices.branches
    )
    # O voto das fotos parecidas nunca vê o próprio evento: as fotos do grupo e as tiradas a até
    # `UNSEEN_WINDOW` dele ficam de fora do índice.
    votes = Votes()
    if settings.index is not None:
        span = None if starts_at is None or ends_at is None else (starts_at, ends_at)
        group_paths = [str(path) for path in paths]
        votes = settings.index.vote(
            settings.index.vectors_of(group_paths),
            exclude_paths=group_paths,
            exclude_span=span,
            window=UNSEEN_WINDOW,
        )
    candidates = build_candidates(
        votes, calendar, settings.usage, allowed=set(choices.tag_paths), hidden_tag=hidden
    )
    request = GroupRequest(
        sources=paths,
        starts_at=starts_at,
        ends_at=ends_at,
        candidates=candidates,
        origin=file_origin(paths),
    )
    result = ask_group(request, choices, settings.model, settings.options, transport)
    similarity = None
    if hidden is not None and result.answer is not None and result.answer.new_tag is not None:
        embedding_model = _embedding_model(database, group_id, settings.model, transport)
        if embedding_model is not None:
            similarity = name_similarity(
                settings.model.base_url,
                embedding_model=embedding_model,
                proposed_name=result.answer.new_tag.name,
                expected_tag=hidden,
                timeout=settings.model.timeout,
                transport=transport,
            )

    # O resultado vai para o banco assim que sai: uma parada ou uma queda perde no máximo o grupo
    # em curso.
    with database.session() as session:
        group = session.get(EvalGroup, group_id)
        assert group is not None
        group.calls = result.calls
        group.seconds = result.seconds
        group.candidates = [candidate.model_dump() for candidate in candidates]
        if result.answer is None:
            failure = result.failure
            assert failure is not None
            group.status = "failed"
            group.failure_reason = failure.reason
            group.raw_text = failure.raw_text
        else:
            answer = result.answer
            group.status = "done"
            group.group_tag = answer.tag
            group.new_tag = (
                None
                if answer.new_tag is None
                else {"branch": answer.new_tag.branch, "name": answer.new_tag.name}
            )
            group.description = answer.description
            group.kind = answer.kind
            group.missing = answer.missing or None
            group.guesses = answer.guesses
            group.alternatives = answer.alternatives
            group.confidence = answer.confidence
            group.attention = answer_attention(answer, candidates)
            group.name_similarity = similarity
            items = session.scalars(
                select(EvalItem).where(EvalItem.group_id == group_id).order_by(EvalItem.id)
            )
            for position, item in enumerate(items):
                item.content_tag = answer.content_tags.get(position)
        session.commit()


def make_work(
    database: StateDatabase,
    run_id: int,
    *,
    timeout: float,
    transport: httpx.BaseTransport | None,
    source: EvalSource | None = None,
) -> Work:
    """O trabalho que processa os grupos pendentes da rodada, na ordem do sorteio: primeiro o sinal
    das fotos parecidas, quando a rodada o usa, e depois os grupos. O andamento conta mídias."""

    def work(context: JobContext) -> None:
        with database.session() as session:
            run = session.get(EvalRun, run_id)
            if run is None:
                return
            similar = run.similar_photos
            tag_paths = list(run.tag_paths)
            settings = _RunSettings(
                ModelSettings(run.base_url, run.model, run.max_side, timeout),
                TagChoices(tag_paths, list(run.branches)),
                CallOptions(run.mosaic_size, run.use_calendar),
                index=None,
                usage={}
                if source is None
                else {tag.path: tag.usage for tag in source.library.suggestible_tags},
            )
            pending = session.execute(
                select(EvalGroup.id, func.count(EvalItem.id))
                .join(EvalItem, EvalItem.group_id == EvalGroup.id)
                .where(EvalGroup.run_id == run_id, EvalGroup.status == "pending")
                .group_by(EvalGroup.id)
                .order_by(EvalGroup.id)
            ).all()
            state = progress(session, run_id)
        done = state.total_media - state.pending_media
        if similar and source is not None:
            signal = prepare_signal(
                context, database, source.loader, source.library.items, set(tag_paths)
            )
            if signal.stopped:
                return
            _record_signal(database, run_id, signal)
            settings = replace(settings, index=signal.index)
            context.begin_phase(PHASE_CLASSIFY, done=done, total=state.total_media)
        for group_id, size in pending:
            # A parada vale depois do grupo em curso.
            if context.stop_requested:
                return
            _process_group(database, group_id, settings, transport)
            done += size
            context.advance(done)

    return work


def _record_signal(database: StateDatabase, run_id: int, signal: SimilarSignal) -> None:
    """A rodada guarda quantas fotos o índice tinha, ou por que o sinal faltou."""
    with database.session() as session:
        run = session.get(EvalRun, run_id)
        assert run is not None
        run.index_photos = signal.photos
        run.similar_note = signal.note
        session.commit()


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


def load_rows(session: Session, run_id: int) -> list[GroupRows]:
    groups = session.scalars(
        select(EvalGroup).where(EvalGroup.run_id == run_id).order_by(EvalGroup.id)
    ).all()
    items = session.scalars(
        select(EvalItem)
        .join(EvalGroup, EvalGroup.id == EvalItem.group_id)
        .where(EvalGroup.run_id == run_id)
        .order_by(EvalItem.id)
    )
    by_group: dict[int, list[EvalItem]] = {}
    for item in items:
        by_group.setdefault(item.group_id, []).append(item)
    return [GroupRows(group, by_group.get(group.id, [])) for group in groups]


def summarize(
    session: Session, run: EvalRun, *, inbox_photos: int | None = None, queued: bool = False
) -> RunReport:
    rows = load_rows(session, run.id)
    report = compute_report(
        rows,
        branches=run.branches,
        embedding_model=run.embedding_model,
        inbox_photos=inbox_photos,
    )
    info = RunInfo(
        id=run.id,
        created_at=run.created_at,
        base_url=run.base_url,
        model=run.model,
        max_side=run.max_side,
        requested_size=run.requested_size,
        seed=run.seed,
        mosaic_size=run.mosaic_size,
        use_calendar=run.use_calendar,
        events_branch=run.events_branch,
        similar_photos=run.similar_photos,
        index_photos=run.index_photos,
        similar_note=run.similar_note,
        status=_run_status(session, run.id, queued=queued),
        processed=sum(1 for row in rows if row.group.status != "pending"),
        total=len(rows),
        hits=report.levels.exact.hits,
        counted=report.levels.exact.total,
        ceiling_hits=report.ceiling.hits,
    )
    return RunReport(run=info, report=report)
