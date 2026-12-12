"""Rotas da classificação em lote, sob `/api/classification`."""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .. import config as config_store
from ..api import (
    get_database,
    get_jobs,
    get_transport,
    load_runnable_config,
    read_library_or_400,
    resolve_model_or_400,
)
from ..config import STOP_AT_PATTERN, ClassificationConfig
from ..jobs import JobInfo, JobRunner, NothingToDo, Prepared
from ..state import StateDatabase
from .batch import BatchLimits
from .events import (
    EventsOverview,
    event_mosaic,
    events_settings,
    pending_event_count,
    summarize_events,
)
from .models import Event
from .service import (
    PHASE_PHOTOS,
    BatchSettings,
    ClassificationSummary,
    FailureInfo,
    drop_failures,
    list_failures,
    make_work,
    next_stop_time,
    plan_classification,
    summarize,
)

router = APIRouter(
    prefix="/api/classification", generate_unique_id_function=lambda route: route.name
)

events_router = APIRouter(
    prefix="/api/events", generate_unique_id_function=lambda route: route.name
)

FAILURES_LIMIT = 200

Jobs = Annotated[JobRunner, Depends(get_jobs)]
Database = Annotated[StateDatabase, Depends(get_database)]
Transport = Annotated[httpx.BaseTransport | None, Depends(get_transport)]


def get_clock(request: Request) -> Callable[[], datetime]:
    return request.app.state.clock


Clock = Annotated[Callable[[], datetime], Depends(get_clock)]


class StartClassificationRequest(BaseModel):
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
) -> JobInfo:
    """Classifica em segundo plano as fotos que ainda não têm resposta, uma por vez."""

    # A fila de fotos, o modelo e o horário de parar são os de quando o lote começa: um lote que
    # espera um inventário classifica o que o inventário registrou.
    def prepare() -> Prepared:
        config = load_runnable_config()
        library = read_library_or_400(config, with_items=False)
        tag_paths = [tag.path for tag in library.suggestible_tags]
        if not tag_paths:
            raise HTTPException(
                status_code=400, detail="O banco do digiKam não tem tag para o modelo sugerir."
            )

        events = events_settings(config.events, library.suggestible_tags)
        with database.session() as session:
            if body.retry_failures:
                drop_failures(session)
            plan = plan_classification(session)
            pending_events = 0 if events is None else pending_event_count(session, events)
        if not plan.queue and not pending_events:
            raise NothingToDo("Nenhuma foto nem evento espera resposta.")

        # O modelo vale para o lote inteiro: resolvido uma vez, antes de qualquer escrita.
        model = resolve_model_or_400(config, transport)

        # O último valor usado fica na configuração, para a próxima vez.
        config.classification = ClassificationConfig(max_items=body.max_items, stop_at=body.stop_at)
        config_store.save_config(config)

        limits = BatchLimits(
            max_items=body.max_items,
            stop_at=None if body.stop_at is None else next_stop_time(body.stop_at, clock()),
        )
        settings = BatchSettings(
            base_url=config.model.base_url,
            model=model.name,
            prompt=config.model.prompt,
            max_side=config.model.max_side,
            timeout=config.model.timeout_seconds,
            tag_paths=tag_paths,
        )
        return Prepared(
            total=plan.total,
            done=plan.done,
            phase=PHASE_PHOTOS,
            work=make_work(
                database, plan, settings, limits, events=events, clock=clock, transport=transport
            ),
        )

    return jobs.submit("classification", prepare)


@router.get("/summary")
def get_classification_summary(database: Database) -> ClassificationSummary:
    with database.session() as session:
        return summarize(session)


@router.get("/failures")
def list_classification_failures(database: Database) -> list[FailureInfo]:
    """As fotos cuja classificação falhou, com o motivo."""
    inbox = config_store.load_config().paths.inbox
    with database.session() as session:
        return list_failures(session, inbox, FAILURES_LIMIT)


@router.get("/events")
def get_classification_events(database: Database) -> EventsOverview:
    """Os eventos achados pelo tempo e o tipo que o modelo sugeriu para cada um."""
    with database.session() as session:
        return summarize_events(session)


@events_router.get("/{event_id}/mosaic", response_class=Response)
def get_event_mosaic(event_id: int, database: Database) -> Response:
    """O mosaico de miniaturas que o modelo vê do evento, montado na hora."""
    max_side = config_store.load_config().model.max_side
    with database.session() as session:
        if session.get(Event, event_id) is None:
            raise HTTPException(status_code=404, detail="Evento não encontrado.")
        mosaic = event_mosaic(session, event_id, max_side)
    if mosaic is None:
        raise HTTPException(status_code=404, detail="O evento não tem miniatura.")
    return Response(content=mosaic, media_type="image/jpeg")
