"""Rotas das duplicatas, sob `/api/duplicates`: a busca de novo, os grupos, a troca de referência,
manter uma cópia (e voltar atrás) e tirar as cópias para a lixeira (D7: prévia e execução)."""

import os
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from sqlalchemy import select

from ..api import get_database, get_jobs, load_config_or_400, preview_changed_response
from ..inventory.duplicates import (
    PHASE_DUPLICATES,
    GroupNotFound,
    ReferenceNotAllowed,
    change_reference,
    library_compared,
    refresh_groups,
    rejoin_returned,
)
from ..inventory.models import LibraryHash
from ..inventory.thumbnails import library_preview, original_thumbnail
from ..jobs import JobContext, JobInfo, JobRunner, Prepared, PreviewChanged
from ..journal import Journal
from ..media import MediaError
from ..mediafiles import media_kind
from ..state import StateDatabase
from .service import (
    CopiesChanged,
    DuplicateGroupsPage,
    DuplicateMovePreview,
    DuplicatesPreviewChanged,
    KeptMediaList,
    NothingKept,
    build_preview,
    forget_kept,
    keep_copies,
    list_groups,
    list_kept,
    make_move_work,
)

router = APIRouter(prefix="/api/duplicates", generate_unique_id_function=lambda route: route.name)

Jobs = Annotated[JobRunner, Depends(get_jobs)]
Database = Annotated[StateDatabase, Depends(get_database)]


GROUPS_PAGE_LIMIT = 50


class ChangeReferenceRequest(BaseModel):
    # A cópia da entrada que passa a ser a referência do grupo.
    item_id: int


class MoveDuplicatesRequest(BaseModel):
    # A impressão digital da prévia que a pessoa viu e os itens que ela deixou marcados: só estes
    # saem; os outros seguem como cópias do grupo.
    fingerprint: str
    item_ids: list[int]


class ItemIdsRequest(BaseModel):
    # Os itens da entrada a que a decisão se aplica.
    item_ids: list[int]


def _preview_or_400(database: StateDatabase) -> DuplicateMovePreview:
    config = load_config_or_400()
    if not config.paths.inbox.strip():
        raise HTTPException(status_code=400, detail="Escolha a pasta de entrada na tela Entrada.")
    with database.session() as session:
        return build_preview(session, config)


@router.post("/preview")
def preview_move_duplicates(database: Database) -> DuplicateMovePreview:
    """O que a execução tiraria agora: cada duplicata marcada e o original dela."""
    return _preview_or_400(database)


@router.post("/move", response_model=JobInfo, responses={409: {"model": DuplicatesPreviewChanged}})
def move_duplicates(
    request: MoveDuplicatesRequest, jobs: Jobs, database: Database
) -> JobInfo | JSONResponse:
    """Confere que a prévia ainda vale e leva, em segundo plano, as duplicatas marcadas na tela
    para a lixeira. O mesmo pedido que ainda espera na fila é a mesma tarefa."""

    # A prévia é conferida quando a mudança começa, e a execução entra no diário só depois da
    # conferência.
    def prepare() -> Prepared:
        preview = _preview_or_400(database)
        if preview.fingerprint != request.fingerprint:
            raise PreviewChanged(
                DuplicatesPreviewChanged(
                    detail=(
                        "A prévia mudou desde que você a abriu. Confira a nova antes de continuar."
                    ),
                    preview=preview,
                )
            )

        chosen = set(request.item_ids)
        selected = [item for item in preview.items if item.item_id in chosen]
        if len(selected) != len(chosen):
            raise HTTPException(status_code=400, detail="Há itens que não estão na prévia.")
        if not selected:
            raise HTTPException(status_code=400, detail="Marque ao menos uma duplicata para mover.")

        run_id = Journal(database).begin_run("move_duplicates")
        return Prepared(
            total=len(selected),
            subject_id=run_id,
            work=make_move_work(database, run_id, selected),
        )

    request_key = f"{request.fingerprint}:{','.join(map(str, sorted(set(request.item_ids))))}"
    try:
        return jobs.submit("move_duplicates", prepare, dedupe_key=request_key)
    except PreviewChanged as changed:
        return preview_changed_response(changed)


def _submit_search(jobs: JobRunner, database: StateDatabase) -> JobInfo:
    """Põe a busca na fila. Uma busca que ainda espera é a mesma."""

    # A configuração é a de quando a busca começa, não a de quando foi pedida.
    def prepare() -> Prepared:
        config = load_config_or_400()
        inbox = config.paths.inbox.strip()
        if not inbox:
            raise HTTPException(
                status_code=400, detail="Escolha a pasta de entrada na tela Entrada."
            )
        compare_library = library_compared(database, config)

        def work(context: JobContext) -> None:
            refresh_groups(
                database,
                inbox,
                config.duplicates.phash_limit,
                compare_library=compare_library,
                max_similarity=config.duplicates.max_similarity,
            )
            context.advance(1)

        return Prepared(total=1, work=work, phase=PHASE_DUPLICATES)

    return jobs.submit("find_duplicates", prepare, dedupe_key="find_duplicates")


@router.post("/search", response_model=JobInfo)
def search_duplicates(jobs: Jobs, database: Database) -> JobInfo:
    """Refaz só a comparação, com a tolerância de agora e os hashes que já estão no cache (da
    entrada e da Biblioteca), em segundo plano. Uma busca que ainda espera na fila é a mesma."""
    return _submit_search(jobs, database)


@router.get("/groups")
def get_duplicate_groups(
    database: Database, offset: int = 0, limit: int = GROUPS_PAGE_LIMIT
) -> DuplicateGroupsPage:
    """Os grupos de duplicatas da última busca, uma página por vez."""
    config = load_config_or_400()
    with database.session() as session:
        return list_groups(session, config, max(offset, 0), min(max(limit, 1), GROUPS_PAGE_LIMIT))


@router.post("/groups/{key}/reference", status_code=204)
def set_group_reference(
    key: str, request: ChangeReferenceRequest, jobs: Jobs, database: Database
) -> None:
    """Troca a cópia que fica num grupo sem mídia da Biblioteca. A escolha sobrevive a uma nova
    busca enquanto o grupo tiver as mesmas cópias."""
    if jobs.current() is not None:
        raise HTTPException(
            status_code=409,
            detail="Espere a tarefa em andamento terminar para trocar a referência.",
        )
    config = load_config_or_400()
    try:
        change_reference(
            database,
            config.paths.inbox,
            key,
            request.item_id,
            config.duplicates.max_similarity,
        )
    except GroupNotFound as error:
        raise HTTPException(
            status_code=404, detail="O grupo mudou: abra a lista de novo."
        ) from error
    except ReferenceNotAllowed as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/keep", status_code=204)
def keep_duplicates(request: ItemIdsRequest, jobs: Jobs, database: Database) -> None:
    """Decide manter as cópias: elas deixam o grupo e seguem o fluxo comum. É decisão no banco, sem
    mexer em arquivo, e se desfaz em `/restore`."""
    if jobs.current() is not None:
        raise HTTPException(
            status_code=409,
            detail="Espere a tarefa em andamento terminar para manter as cópias.",
        )
    if not request.item_ids:
        raise HTTPException(status_code=400, detail="Escolha ao menos uma cópia para manter.")
    try:
        keep_copies(database, request.item_ids)
    except CopiesChanged as error:
        raise HTTPException(
            status_code=400, detail="O grupo mudou: abra a lista de novo."
        ) from error


@router.post("/restore", status_code=204)
def restore_duplicates(request: ItemIdsRequest, jobs: Jobs, database: Database) -> None:
    """Apaga a decisão de manter e devolve a mídia ao grupo na mesma chamada, comparando só ela com
    os hashes guardados."""
    if jobs.current() is not None:
        raise HTTPException(
            status_code=409,
            detail="Espere a tarefa em andamento terminar para voltar a ser duplicata.",
        )
    if not request.item_ids:
        raise HTTPException(status_code=400, detail="Escolha ao menos uma mídia mantida.")
    try:
        paths = forget_kept(database, request.item_ids)
    except NothingKept as error:
        raise HTTPException(
            status_code=404, detail="A mídia já não está mantida: abra a lista de novo."
        ) from error
    rejoin_returned(database, paths)


@router.get("/kept")
def get_kept_duplicates(database: Database) -> KeptMediaList:
    """As mídias que a pessoa decidiu manter, para ela poder voltar atrás."""
    config = load_config_or_400()
    with database.session() as session:
        return list_kept(session, config)


def _library_photo(database: StateDatabase, path: str) -> str:
    """O caminho de uma foto que o cache da Biblioteca conhece: o da requisição só vale se for
    igual a um dele."""
    with database.session() as session:
        known = session.scalar(select(LibraryHash.id).where(LibraryHash.path == path))
    if known is None:
        raise HTTPException(status_code=404, detail="A Biblioteca não tem mídia com este caminho.")
    if media_kind(path) != "photo":
        raise HTTPException(status_code=404, detail="A mídia não é uma foto.")
    return os.path.normpath(path)


@router.get("/library/thumbnail", response_class=FileResponse)
def get_library_thumbnail(path: str, database: Database) -> FileResponse:
    """A miniatura de uma foto da Biblioteca, identificada pelo caminho dela."""
    photo = _library_photo(database, path)
    try:
        target = original_thumbnail(photo)
    except (OSError, MediaError) as error:
        raise HTTPException(status_code=404, detail="Não foi possível ler a mídia.") from error
    return FileResponse(target, media_type="image/webp")


@router.get("/library/preview", response_class=FileResponse)
def get_library_preview(path: str, database: Database) -> FileResponse:
    """A imagem de até 1600 px de uma foto da Biblioteca, para a comparação; o original só é
    lido."""
    photo = _library_photo(database, path)
    try:
        target = library_preview(photo)
    except (OSError, MediaError) as error:
        raise HTTPException(status_code=404, detail="Não foi possível ler a mídia.") from error
    return FileResponse(target, media_type="image/webp")
