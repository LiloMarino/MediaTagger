"""Rotas da classificação em lote, sob `/api/classification`."""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .. import config as config_store
from ..api import (
    get_database,
    get_embedder_loader,
    get_jobs,
    get_transport,
    load_runnable_config,
    read_library_or_400,
    resolve_model_or_400,
)
from ..config import STOP_AT_PATTERN
from ..evaluation.level_zero import automatic_cutoff
from ..jobs import JobInfo, JobRunner, NothingToDo, Prepared
from ..similarity.embedder import EmbedderLoader
from ..state import StateDatabase
from .batch import BatchLimits
from .calendar import CalendarIndex
from .events_branch import EventsBranchInfo, deduce_events_branch
from .group_call import CallOptions, TagChoices
from .service import (
    PHASE_CLASSIFY,
    PHASE_SIMILAR,
    BatchSettings,
    ClassificationSummary,
    FailureInfo,
    SimilarSource,
    drop_failures,
    image_groups_enabled,
    list_failures,
    make_similar_work,
    make_work,
    measure_plan,
    next_stop_time,
    summarize,
)

router = APIRouter(
    prefix="/api/classification", generate_unique_id_function=lambda route: route.name
)

FAILURES_LIMIT = 200

Jobs = Annotated[JobRunner, Depends(get_jobs)]
Database = Annotated[StateDatabase, Depends(get_database)]
Transport = Annotated[httpx.BaseTransport | None, Depends(get_transport)]
Embedder = Annotated[EmbedderLoader, Depends(get_embedder_loader)]


def get_clock(request: Request) -> Callable[[], datetime]:
    return request.app.state.clock


Clock = Annotated[Callable[[], datetime], Depends(get_clock)]


ClassificationMode = Literal["level_zero", "model"]


class StartClassificationRequest(BaseModel):
    # `level_zero` classifica pelas fotos parecidas, sem o modelo de visão; `model` pergunta ao
    # modelo os grupos que o nível 0 não resolveu.
    mode: ClassificationMode = "model"
    # Quantas mídias o lote classifica, e o horário local ("HH:MM") em que ele para; vazios, sem
    # limite.
    max_items: int | None = Field(default=None, ge=1)
    stop_at: str | None = Field(default=None, pattern=STOP_AT_PATTERN)
    # As fotos que falharam voltam à fila antes de o lote começar.
    retry_failures: bool = False


@router.post("/run")
def start_classification(
    body: StartClassificationRequest,
    jobs: Jobs,
    database: Database,
    transport: Transport,
    clock: Clock,
    embedder: Embedder,
) -> JobInfo:
    """Classifica em segundo plano as fotos que ainda não têm resposta, uma por vez."""

    # A fila de grupos, o modelo e o horário de parar são os de quando o lote começa: um lote que
    # espera um inventário classifica o que o inventário registrou.
    def prepare() -> Prepared:
        config = load_runnable_config()
        library = read_library_or_400(config, with_items=True)
        tag_paths = [tag.path for tag in library.suggestible_tags]
        if not tag_paths:
            raise HTTPException(
                status_code=400, detail="O banco do digiKam não tem tag para o modelo sugerir."
            )

        by_image = config.classification.similar_photos
        if body.mode == "level_zero" and not by_image:
            raise HTTPException(
                status_code=400,
                detail="Ligue as fotos parecidas na Configuração para classificar sem o modelo.",
            )
        with database.session() as session:
            if body.retry_failures:
                drop_failures(session)
            size = measure_plan(session, by_image=by_image)
            cutoff = automatic_cutoff(session)
        if size.waiting_groups == 0:
            raise NothingToDo("Nenhum grupo espera resposta.")

        # O nível 0 não precisa do servidor do modelo nem dos limites do lote.
        if body.mode == "level_zero":
            return Prepared(
                total=size.total,
                done=size.done,
                phase=PHASE_SIMILAR,
                work=make_similar_work(
                    database,
                    SimilarSource(embedder, library.items, set(tag_paths), library.excluded_tags),
                    cutoff,
                ),
            )

        # O modelo vale para o lote inteiro: resolvido uma vez, antes de qualquer escrita.
        model = resolve_model_or_400(config, transport)

        # O último valor usado fica na configuração, para a próxima vez.
        config.classification = config.classification.model_copy(
            update={"max_items": body.max_items, "stop_at": body.stop_at}
        )
        config_store.save_config(config)

        limits = BatchLimits(
            max_items=body.max_items,
            stop_at=None if body.stop_at is None else next_stop_time(body.stop_at, clock()),
        )
        branch = deduce_events_branch(config.classification.events_branch, library).effective
        settings = BatchSettings(
            base_url=config.model.base_url,
            model=model.name,
            max_side=config.model.max_side,
            timeout=config.model.timeout_seconds,
            choices=TagChoices(
                tag_paths,
                [tag.path for tag in library.branch_tags],
                [tag.path for tag in library.tags],
            ),
            calendar_index=CalendarIndex.build(library.items, branch),
            usage={tag.path: tag.usage for tag in library.suggestible_tags},
            events_branch=branch,
            options=CallOptions(),
        )
        similar = (
            SimilarSource(embedder, library.items, set(tag_paths), library.excluded_tags)
            if by_image
            else None
        )
        return Prepared(
            total=size.total,
            done=size.done,
            phase=PHASE_CLASSIFY if similar is not None else None,
            work=make_work(
                database,
                settings,
                limits,
                clock=clock,
                transport=transport,
                similar=similar,
                cutoff=cutoff,
            ),
        )

    return jobs.submit("level_zero" if body.mode == "level_zero" else "classification", prepare)


@router.get("/summary")
def get_classification_summary(database: Database) -> ClassificationSummary:
    with database.session() as session:
        return summarize(session, by_image=image_groups_enabled())


@router.get("/failures")
def list_classification_failures(database: Database) -> list[FailureInfo]:
    """As fotos cuja classificação falhou, com o motivo."""
    inbox = config_store.load_config().paths.inbox
    with database.session() as session:
        return list_failures(session, inbox, FAILURES_LIMIT)


@router.get("/events-branch")
def get_events_branch() -> EventsBranchInfo:
    """O ramo da árvore do digiKam que organiza os eventos, deduzido das mídias da Biblioteca."""
    config = load_runnable_config()
    library = read_library_or_400(config, with_items=True)
    return deduce_events_branch(config.classification.events_branch, library)
