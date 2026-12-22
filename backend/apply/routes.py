"""Rotas de aplicar a revisão, sob `/api/apply`."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ..api import (
    Catalog,
    CatalogReader,
    get_database,
    get_jobs,
    load_config_or_400,
    preview_changed_response,
    read_library_or_400,
)
from ..catalog import catalog_configured, missing_catalog_message, uses_digikam
from ..classification.events_branch import deduce_events_branch
from ..jobs import JobInfo, JobRunner, Prepared, PreviewChanged
from ..journal import Journal
from ..state import StateDatabase
from ..xmp import ExifTool, XmpError, key_of
from .service import (
    PHASE_LIBRARY,
    PHASE_SIDECARS,
    ApplyCheck,
    ApplyConfigError,
    ApplyPlan,
    ApplyPreview,
    ApplyPreviewChanged,
    build_plan,
    check_applied,
    latest_applied_run,
    make_apply_work,
    moved_to_library,
)

router = APIRouter(prefix="/api/apply", generate_unique_id_function=lambda route: route.name)


def get_exiftool(request: Request) -> ExifTool:
    return request.app.state.exiftool


Jobs = Annotated[JobRunner, Depends(get_jobs)]
Database = Annotated[StateDatabase, Depends(get_database)]
Tool = Annotated[ExifTool, Depends(get_exiftool)]


class ApplyRequest(BaseModel):
    # A impressão digital da prévia que a pessoa viu.
    fingerprint: str


def _plan_or_400(database: StateDatabase, exiftool: ExifTool, catalog: CatalogReader) -> ApplyPlan:
    config = load_config_or_400()
    if not catalog_configured(config):
        raise HTTPException(status_code=400, detail=missing_catalog_message(config))
    # Sem o digiKam, o ramo de eventos sai das mídias da Biblioteca: a pasta do evento depende dele.
    event_folders = not uses_digikam(config)
    library = read_library_or_400(config, catalog, with_items=event_folders)
    branch = (
        deduce_events_branch(config.classification.events_branch, library).effective
        if event_folders
        else None
    )
    try:
        exiftool.executable()
        with database.session() as session:
            return build_plan(
                session,
                exiftool,
                config,
                [tag.path for tag in library.tags],
                event_folders=event_folders,
                events_branch=branch,
            )
    except (XmpError, ApplyConfigError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/preview")
def preview_apply(database: Database, exiftool: Tool, catalog: Catalog) -> ApplyPreview:
    """O que aplicar a revisão faria agora: os sidecars, a Biblioteca, a lixeira e os nomes que
    já existem no destino."""
    return _plan_or_400(database, exiftool, catalog).preview


@router.post("", response_model=JobInfo, responses={409: {"model": ApplyPreviewChanged}})
def apply_review(
    request: ApplyRequest, jobs: Jobs, database: Database, exiftool: Tool, catalog: Catalog
) -> JobInfo | JSONResponse:
    """Confere que a prévia ainda vale e aplica a revisão em segundo plano: grava as tags nos
    sidecars e leva cada mídia para o destino."""

    # A prévia é conferida quando a aplicação começa, e a execução entra no diário só depois da
    # conferência: uma prévia que deixou de valer não deixa operação nenhuma.
    def prepare() -> Prepared:
        plan = _plan_or_400(database, exiftool, catalog)
        if plan.preview.fingerprint != request.fingerprint:
            raise PreviewChanged(
                ApplyPreviewChanged(
                    detail=(
                        "A prévia mudou desde que você a abriu. Confira a nova antes de aplicar."
                    ),
                    preview=plan.preview,
                )
            )
        if plan.preview.photos == 0:
            raise HTTPException(status_code=400, detail="Não há nada a aplicar.")
        run_id = Journal(database).begin_run("apply")
        return Prepared(
            total=len(plan.writes) if plan.writes else len(plan.moves),
            subject_id=run_id,
            work=make_apply_work(database, run_id, exiftool, plan.writes, plan.moves),
            phase=PHASE_SIDECARS if plan.writes else PHASE_LIBRARY,
        )

    try:
        return jobs.submit("apply", prepare)
    except PreviewChanged as changed:
        return preview_changed_response(changed)


@router.get("/check")
def check_apply(database: Database, exiftool: Tool, catalog: Catalog) -> ApplyCheck:
    """Confere no digiKam, num snapshot novo, as mídias que a última aplicação levou para a
    Biblioteca: se ele já as tem e se cada uma tem as tags do sidecar. Sem o digiKam, não há o que
    conferir."""
    config = load_config_or_400()
    if not uses_digikam(config):
        raise HTTPException(status_code=400, detail="Sem o digiKam, não há conferência a fazer.")
    if not catalog_configured(config):
        raise HTTPException(status_code=400, detail=missing_catalog_message(config))
    with database.session() as session:
        run = latest_applied_run(session)
        if run is None:
            raise HTTPException(status_code=404, detail="Nenhuma aplicação para conferir.")
        run_id = run.id
        destinations = moved_to_library(session, run_id, config.paths.library)
    library = read_library_or_400(config, catalog, with_items=True)
    items = {key_of(str(item.path)): item.tags for item in library.items}
    try:
        exiftool.executable()
        not_found, missing_tags, ok = check_applied(
            destinations, exiftool, items, config.paths.library
        )
    except XmpError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return ApplyCheck(
        run_id=run_id,
        checked=len(destinations),
        ok=ok,
        not_found=not_found,
        missing_tags=missing_tags,
    )
