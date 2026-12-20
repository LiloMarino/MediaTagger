"""A rota do fluxo, sob `/api/flow`: as contagens que a barra de cima mostra em cada etapa."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .api import get_database, get_jobs
from .classification import service as classification
from .cleanup.service import summarize as summarize_cleanup
from .inventory import service as inventory
from .jobs import JobRunner
from .review import service as review
from .state import StateDatabase
from .trash.service import list_trash

router = APIRouter(prefix="/api/flow", generate_unique_id_function=lambda route: route.name)

Jobs = Annotated[JobRunner, Depends(get_jobs)]
Database = Annotated[StateDatabase, Depends(get_database)]


class FlowProgress(BaseModel):
    done: int
    total: int


class FlowCounts(BaseModel):
    """Uma contagem por etapa do fluxo, lida das mesmas funções que as telas de cada etapa usam."""

    # Entrada: fotos e vídeos presentes na pasta de entrada, e o resto, só contado.
    inbox: int
    inbox_photos: int
    inbox_videos: int
    inbox_others: int
    # Duplicatas: as marcadas na última rodada (exatas e perceptuais); nulo até a primeira rodada.
    duplicates: int | None
    duplicates_exact: int | None
    duplicates_perceptual: int | None
    # Limpeza: as fotos marcadas para descarte (decididas por quem usa ou sugeridas pelo app).
    cleanup: int
    # Classificação: as fotos que esperam resposta e, com um lote rodando, o andamento dele.
    waiting: int
    classifying: FlowProgress | None
    # Classificação: as fotos a classificar e como as já respondidas se dividem.
    eligible: int
    answered: int
    suggestion: int
    new_tag: int
    none_of_these: int
    failed: int
    # Revisão: as fotos a revisar, com ou sem edição, e as fotos com resposta do modelo.
    to_review: int
    review_answered: int
    # Aplicar: as fotos já decididas na revisão (aprovadas e rejeitadas).
    ready: int
    approved: int
    rejected: int
    # Lixeira do app: as mídias que estão nela.
    trash: int


@router.get("")
def get_flow(jobs: Jobs, database: Database) -> FlowCounts:
    job = jobs.current()
    with database.session() as session:
        entry = inventory.summarize(session, running=job is not None and job.kind == "inventory")
        cleaned = summarize_cleanup(session)
        classified = classification.summarize(
            session, by_image=classification.image_groups_enabled()
        )
        reviewed = review.summarize(session)
        trashed = len(list_trash(session))

    marks = entry.duplicates
    exact = None if marks is None else marks.exact_in_library + marks.exact_in_inbox
    perceptual = None if marks is None else marks.perceptual
    last_job = classified.last_job
    batch = (
        FlowProgress(done=last_job.done, total=last_job.total or 0)
        if last_job is not None and last_job.status == "running"
        else None
    )
    return FlowCounts(
        inbox=entry.photos + entry.videos,
        inbox_photos=entry.photos,
        inbox_videos=entry.videos,
        inbox_others=entry.others,
        duplicates=None if exact is None or perceptual is None else exact + perceptual,
        duplicates_exact=exact,
        duplicates_perceptual=perceptual,
        cleanup=cleaned.marked,
        waiting=classified.waiting,
        classifying=batch,
        eligible=classified.eligible,
        answered=classified.suggestion + classified.new_tag + classified.none_of_these,
        suggestion=classified.suggestion,
        new_tag=classified.new_tag,
        none_of_these=classified.none_of_these,
        failed=classified.failed,
        to_review=reviewed.to_review + reviewed.edited,
        review_answered=reviewed.answered,
        ready=reviewed.approved + reviewed.rejected,
        approved=reviewed.approved,
        rejected=reviewed.rejected,
        trash=trashed,
    )
