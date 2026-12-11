"""Rotas de aplicar a revisão, sob `/api/apply`."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ..api import get_database, get_jobs, load_config_or_400, read_library_or_400
from ..jobs import JobBusyError, JobInfo, JobRunner
from ..journal import Journal
from ..state import StateDatabase
from ..xmp import ExifTool, XmpError
from .service import (
    SidecarPlan,
    SidecarPreview,
    SidecarsPreviewChanged,
    build_plan,
    make_write_work,
)

router = APIRouter(prefix="/api/apply", generate_unique_id_function=lambda route: route.name)


def get_exiftool(request: Request) -> ExifTool:
    return request.app.state.exiftool


Jobs = Annotated[JobRunner, Depends(get_jobs)]
Database = Annotated[StateDatabase, Depends(get_database)]
Tool = Annotated[ExifTool, Depends(get_exiftool)]


class WriteSidecarsRequest(BaseModel):
    # A impressão digital da prévia que a pessoa viu.
    fingerprint: str


def _plan_or_400(database: StateDatabase, exiftool: ExifTool) -> SidecarPlan:
    config = load_config_or_400()
    if not config.digikam.database.strip():
        raise HTTPException(status_code=400, detail="Escolha o banco do digiKam na Configuração.")
    library = read_library_or_400(config, with_items=False)
    try:
        exiftool.executable()
        with database.session() as session:
            return build_plan(session, exiftool, [tag.path for tag in library.tags])
    except XmpError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/sidecars/preview")
def preview_sidecars(database: Database, exiftool: Tool) -> SidecarPreview:
    """O que a gravação faria agora: os sidecars que nascem, os que ganham tags e as tags."""
    return _plan_or_400(database, exiftool).preview


@router.post(
    "/sidecars", response_model=JobInfo, responses={409: {"model": SidecarsPreviewChanged}}
)
def write_sidecars(
    request: WriteSidecarsRequest, jobs: Jobs, database: Database, exiftool: Tool
) -> JobInfo | JSONResponse:
    """Confere que a prévia ainda vale e grava, em segundo plano, as tags aprovadas nos sidecars."""
    try:
        jobs.ensure_idle()
    except JobBusyError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error

    plan = _plan_or_400(database, exiftool)
    if plan.preview.fingerprint != request.fingerprint:
        changed = SidecarsPreviewChanged(
            detail="A prévia mudou desde que você a abriu. Confira a nova antes de gravar.",
            preview=plan.preview,
        )
        return JSONResponse(changed.model_dump(mode="json"), status_code=409)
    if not plan.writes:
        raise HTTPException(status_code=400, detail="Não há tags a gravar nos sidecars.")

    journal = Journal(database)
    run_id = journal.begin_run("write_sidecars")
    try:
        return jobs.start(
            "write_sidecars",
            run_id,
            done=0,
            total=len(plan.writes),
            work=make_write_work(database, run_id, exiftool, plan.writes),
        )
    except JobBusyError as error:
        journal.discard_run(run_id)
        raise HTTPException(status_code=409, detail=str(error)) from error
