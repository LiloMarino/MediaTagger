"""A prévia e a execução de aplicar a revisão: gravar as tags aprovadas nos sidecars e levar cada
mídia para a Biblioteca (aprovadas), para a pasta de rejeitadas ou para a de duplicatas."""

import hashlib
import json
import os
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import AppConfig
from ..folders import is_within, resolve_destination_folder
from ..inventory.models import InventoryItem
from ..inventory.service import mark_moved, relative_to_inbox
from ..jobs import JobContext, Work
from ..journal import SIDECAR_SUFFIX, Journal, JournalOperation, JournalRun, copy_atomically
from ..moves import Collision, collision_of, sha256_of
from ..review.service import review_outcome
from ..state import StateDatabase
from ..xmp import (
    Runner,
    SidecarContent,
    XmpError,
    append_tags,
    create_sidecar,
    key_of,
    read_sidecars,
)

PHASE_SIDECARS = "Sidecars"
PHASE_LIBRARY = "Biblioteca"


class ApplyConfigError(Exception):
    """A configuração não tem o que aplicar precisa; a mensagem é o que fazer."""


class SidecarTagCount(BaseModel):
    tag: str
    # Quantas mídias ainda não têm a tag no sidecar e vão recebê-la.
    media_count: int
    # A tag não existe na árvore do digiKam: a gravação a cria no primeiro scan.
    is_new: bool


class SidecarPreview(BaseModel):
    # As fotos aprovadas na revisão.
    approved: int
    # Aprovadas com tag, sem sidecar: o sidecar nasce na gravação.
    to_create: int
    # Aprovadas com tag, com sidecar que ainda não tem todas as tags: o sidecar ganha as que faltam.
    to_update: int
    # Aprovadas com tag, cujo sidecar já tem todas elas: nada é gravado.
    already_complete: int
    # Aprovadas sem nenhuma tag: ficam sem sidecar.
    without_tags: int
    tags: list[SidecarTagCount]


class YearCount(BaseModel):
    year: int
    # Quantas aprovadas vão para a pasta desse ano.
    media_count: int


class NameCollision(BaseModel):
    """Uma mídia cujo nome já existe no destino."""

    path: str
    # O caminho relativo à entrada.
    relative: str
    destination: str
    # O destino tem o mesmo conteúdo (vai para as duplicatas) ou outro (fica na entrada).
    same_content: bool


class LibraryPreview(BaseModel):
    library_folder: str
    # As fotos aprovadas na revisão.
    approved: int
    # Aprovadas sem data de captura: sem ela não há pasta do ano, e ficam na entrada.
    without_date: int
    # As que chegam à pasta do ano: aprovadas sem colisão de nome.
    to_library: int
    years: list[YearCount]
    # As fotos rejeitadas na revisão.
    rejected: int
    # A pasta de rejeitadas da configuração; vazia, as rejeitadas ficam na entrada.
    rejected_folder: str | None
    # As rejeitadas que chegam à pasta de rejeitadas (sem colisão de nome).
    to_rejected: int
    # A pasta de duplicatas, para onde vai a mídia cujo nome existe no destino com o mesmo
    # conteúdo; vazia, ela fica na entrada.
    duplicates_folder: str | None
    collisions: list[NameCollision]


class ApplyPreview(BaseModel):
    sidecars: SidecarPreview
    library: LibraryPreview
    # Quantas fotos distintas a execução toca: as que ganham sidecar e as que de fato se movem
    # (a pasta do ano, a de rejeitadas ou a de duplicatas).
    photos: int
    # O SHA-256 do que a execução vai fazer: o servidor confere que o que vai ser feito é o que
    # a pessoa viu.
    fingerprint: str


class ApplyPreviewChanged(BaseModel):
    """A resposta 409 da execução quando a prévia mudou: a nova vem junto."""

    detail: str
    preview: ApplyPreview


@dataclass(frozen=True)
class PlannedWrite:
    path: str
    sidecar: str
    # As tags que o sidecar ainda não tem, na ordem da revisão.
    tags: tuple[str, ...]
    # O hash do sidecar que existe agora; vazio quando ele não existe.
    sidecar_sha256: str | None


@dataclass(frozen=True)
class PlannedMove:
    item_id: int
    path: str
    destination: str
    # Para onde a mídia vai quando o nome já existe no destino com o mesmo conteúdo; vazio sem a
    # pasta de duplicatas.
    duplicate_destination: str | None
    # As tags finais: a mídia só sai da entrada com o sidecar que já as tem.
    tags: tuple[str, ...]
    # A colisão que existia na prévia.
    collision: Collision | None


@dataclass(frozen=True)
class ApplyPlan:
    preview: ApplyPreview
    writes: list[PlannedWrite]
    moves: list[PlannedMove]


@dataclass(frozen=True)
class MovePlan:
    approved: list[PlannedMove]
    rejected: list[PlannedMove]
    # O ano de cada aprovada, na ordem de `approved`.
    years: list[int]
    # Aprovadas sem data de captura: não entram em `approved`.
    without_date: int
    rejected_folder: str | None
    duplicates_folder: str | None


def _fingerprint(
    audited: Sequence[tuple[str, tuple[str, ...], str | None]],
    without_tags: Sequence[str],
    new_tags: Sequence[str],
    moves: Sequence[PlannedMove],
    folders: Sequence[str | None],
) -> str:
    content = {
        "media": [[path, list(tags), sha] for path, tags, sha in audited],
        "without_tags": list(without_tags),
        "new_tags": list(new_tags),
        "moves": [
            [
                move.path,
                move.destination,
                move.duplicate_destination,
                list(move.tags),
                move.collision,
            ]
            for move in moves
        ],
        "folders": list(folders),
    }
    return hashlib.sha256(
        json.dumps(content, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def _plan_moves(
    session: Session,
    config: AppConfig,
    approved_tags: dict[int, tuple[str, ...]],
    rejected: list[int],
) -> MovePlan:
    """As mídias aprovadas (para a pasta do ano) e as rejeitadas (para a pasta de rejeitadas), com
    o destino de cada uma e a colisão de nome que já existe. As pastas de rejeitadas e de
    duplicatas vêm vazias quando não configuradas."""
    inbox = config.paths.inbox
    library = os.path.normpath(config.paths.library)
    rejected_folder = (
        resolve_destination_folder(config, config.paths.rejected, "de rejeitadas")
        if config.paths.rejected.strip()
        else None
    )
    duplicates_folder = (
        resolve_destination_folder(config, config.paths.duplicates, "de duplicatas")
        if config.paths.duplicates.strip()
        else None
    )

    def duplicate_destination(path: str) -> str | None:
        if duplicates_folder is None:
            return None
        return os.path.join(duplicates_folder, relative_to_inbox(path, inbox))

    rows = {
        item_id: (path, taken_at)
        for item_id, path, taken_at in session.execute(
            select(InventoryItem.id, InventoryItem.path, InventoryItem.taken_at).where(
                InventoryItem.id.in_([*approved_tags, *rejected])
            )
        )
    }
    approved_moves: list[PlannedMove] = []
    years: list[int] = []
    without_date = 0
    for item_id, tags in approved_tags.items():
        path, taken_at = rows[item_id]
        if taken_at is None:
            without_date += 1
            continue
        destination = os.path.join(library, str(taken_at.year), os.path.basename(path))
        approved_moves.append(
            PlannedMove(
                item_id,
                path,
                destination,
                duplicate_destination(path),
                tags,
                collision_of(path, destination),
            )
        )
        years.append(taken_at.year)
    rejected_moves: list[PlannedMove] = []
    if rejected_folder is not None:
        for item_id in rejected:
            path, _ = rows[item_id]
            destination = os.path.join(rejected_folder, relative_to_inbox(path, inbox))
            rejected_moves.append(
                PlannedMove(
                    item_id,
                    path,
                    destination,
                    duplicate_destination(path),
                    (),
                    collision_of(path, destination),
                )
            )
    return MovePlan(
        approved_moves, rejected_moves, years, without_date, rejected_folder, duplicates_folder
    )


def _moves_for_real(move: PlannedMove) -> bool:
    """A mídia sai da entrada: sem colisão, ou com a mesma foto no destino e a pasta de duplicatas
    para recebê-la."""
    if move.collision is None:
        return True
    return move.collision == "same_content" and move.duplicate_destination is not None


def build_plan(
    session: Session, runner: Runner, config: AppConfig, library_tags: Sequence[str]
) -> ApplyPlan:
    """O que aplicar a revisão faz agora. Das fotos aprovadas com tag: as tags que o sidecar
    existente ainda não tem (o `XMP-digiKam:TagsList`, o campo de onde o digiKam lê as tags). De
    toda mídia decidida: o destino e a colisão de nome que já existe nele."""
    if not config.paths.inbox.strip():
        raise ApplyConfigError("Escolha a pasta de entrada na Configuração.")
    if not config.paths.library.strip():
        raise ApplyConfigError("Escolha a Biblioteca na Configuração.")
    outcome = review_outcome(session)
    known = set(library_tags)
    tagged = [photo for photo in outcome.approved if photo.tags]
    without_tags = [photo.path for photo in outcome.approved if not photo.tags]

    sidecars = {photo.path: photo.path + SIDECAR_SUFFIX for photo in tagged}
    existing = [sidecar for sidecar in sidecars.values() if os.path.isfile(sidecar)]
    contents = read_sidecars(runner, existing)

    audited: list[tuple[str, tuple[str, ...], str | None]] = []
    writes: list[PlannedWrite] = []
    counts: dict[str, int] = {}
    to_create = to_update = already_complete = 0
    for photo in tagged:
        sidecar = sidecars[photo.path]
        digest = sha256_of(sidecar) if sidecar in existing else None
        content = contents.get(key_of(sidecar))
        present = set(content.tags) if content is not None else set()
        missing = tuple(dict.fromkeys(tag for tag in photo.tags if tag not in present))
        audited.append((photo.path, missing, digest))
        if not missing:
            already_complete += 1
            continue
        writes.append(PlannedWrite(photo.path, sidecar, missing, digest))
        if digest is None:
            to_create += 1
        else:
            to_update += 1
        for tag in missing:
            counts[tag] = counts.get(tag, 0) + 1

    tags = [
        SidecarTagCount(tag=tag, media_count=count, is_new=tag not in known)
        for tag, count in sorted(counts.items())
    ]
    new_tags = [entry.tag for entry in tags if entry.is_new]
    sidecar_preview = SidecarPreview(
        approved=len(outcome.approved),
        to_create=to_create,
        to_update=to_update,
        already_complete=already_complete,
        without_tags=len(without_tags),
        tags=tags,
    )

    move_plan = _plan_moves(
        session,
        config,
        {photo.item_id: tuple(photo.tags) for photo in outcome.approved},
        outcome.rejected,
    )
    moves = [*move_plan.approved, *move_plan.rejected]
    year_counts: dict[int, int] = {}
    for move, year in zip(move_plan.approved, move_plan.years, strict=True):
        if move.collision is None:
            year_counts[year] = year_counts.get(year, 0) + 1
    collisions = [
        NameCollision(
            path=move.path,
            relative=relative_to_inbox(move.path, config.paths.inbox),
            destination=move.destination,
            same_content=move.collision == "same_content",
        )
        for move in moves
        if move.collision is not None
    ]
    library_folder = os.path.normpath(config.paths.library)
    library_preview = LibraryPreview(
        library_folder=library_folder,
        approved=len(outcome.approved),
        without_date=move_plan.without_date,
        to_library=sum(year_counts.values()),
        years=[
            YearCount(year=year, media_count=count) for year, count in sorted(year_counts.items())
        ],
        rejected=len(outcome.rejected),
        rejected_folder=move_plan.rejected_folder,
        to_rejected=sum(1 for move in move_plan.rejected if move.collision is None),
        duplicates_folder=move_plan.duplicates_folder,
        collisions=collisions,
    )
    # A mesma foto com escrita e com movimentação conta uma vez.
    touched = {write.path for write in writes} | {
        move.path for move in moves if _moves_for_real(move)
    }
    preview = ApplyPreview(
        sidecars=sidecar_preview,
        library=library_preview,
        photos=len(touched),
        fingerprint=_fingerprint(
            audited,
            without_tags,
            new_tags,
            moves,
            [library_folder, move_plan.rejected_folder, move_plan.duplicates_folder],
        ),
    )
    return ApplyPlan(preview, writes, moves)


def make_apply_work(
    database: StateDatabase,
    run_id: int,
    runner: Runner,
    writes: Sequence[PlannedWrite],
    moves: Sequence[PlannedMove],
) -> Work:
    """O trabalho da execução, num run só do diário: a fase Sidecars grava as tags, uma mídia por
    vez, e a fase Biblioteca leva cada mídia ao destino com o sidecar na frente. Cada resultado
    entra no diário assim que sai, e a parada vale depois da mídia em curso."""
    journal = Journal(database)

    def write_one(planned: PlannedWrite) -> None:
        sidecar = planned.sidecar
        if not os.path.isfile(planned.path):
            journal.record_skip(
                run_id, "sidecar_write", sidecar, sidecar, "A mídia não está mais no lugar."
            )
            return
        current = sha256_of(sidecar) if os.path.isfile(sidecar) else None
        if current != planned.sidecar_sha256:
            journal.record_skip(
                run_id, "sidecar_write", sidecar, sidecar, "O sidecar mudou depois da prévia."
            )
            return

        # A operação está no diário, pendente, antes de qualquer arquivo mudar.
        existed = current is not None
        write = journal.begin_sidecar_write(run_id, sidecar, existed)
        try:
            if write.backup_path is not None:
                copy_atomically(sidecar, write.backup_path)
            else:
                create_sidecar(runner, planned.path, sidecar)
            append_tags(runner, sidecar, planned.tags)
            digest = sha256_of(sidecar)
        except (XmpError, OSError) as error:
            # O sidecar que nasceu nesta operação não sobra pela metade.
            if not existed and os.path.lexists(sidecar):
                os.remove(sidecar)
            journal.resolve(write.operation_id, "failed", str(error))
            return
        verb = "acrescentadas ao sidecar" if existed else "no sidecar novo"
        journal.resolve(write.operation_id, "done", f"{len(planned.tags)} tags {verb}.", digest)

    def sidecar_contents() -> dict[str, SidecarContent]:
        """O que os sidecars têm depois da fase 1, lido do disco."""
        sidecars = [move.path + SIDECAR_SUFFIX for move in moves if move.tags]
        try:
            return read_sidecars(runner, [path for path in sidecars if os.path.isfile(path)])
        except XmpError:
            return {}

    def move_one(planned: PlannedMove, contents: dict[str, SidecarContent]) -> None:
        path = planned.path
        if not os.path.isfile(path):
            journal.record_skip(
                run_id, "media", path, planned.destination, "A mídia não está mais no lugar."
            )
            return
        if planned.tags:
            content = contents.get(key_of(path + SIDECAR_SUFFIX))
            present = set(content.tags) if content is not None else set()
            if not set(planned.tags) <= present:
                journal.record_skip(
                    run_id,
                    "media",
                    path,
                    planned.destination,
                    "Fica na entrada: o sidecar não tem todas as tags da revisão "
                    "(a gravação falhou ou foi pulada).",
                )
                return
        destination = planned.destination
        # O nome no destino é conferido de novo na hora de mover.
        collision = collision_of(path, destination)
        if collision == "different_content":
            journal.record_skip(
                run_id,
                "media",
                path,
                destination,
                "Fica na entrada: já existe um arquivo com esse nome e outro conteúdo.",
            )
            return
        if collision == "same_content":
            if planned.duplicate_destination is None:
                journal.record_skip(
                    run_id,
                    "media",
                    path,
                    destination,
                    "Fica na entrada: o destino já tem esta mídia e a pasta de duplicatas não "
                    "está na Configuração.",
                )
                return
            destination = planned.duplicate_destination
        result = journal.move_with_sidecar(run_id, path, destination)
        if result.status == "done":
            mark_moved(database, planned.item_id)

    def work(context: JobContext) -> None:
        try:
            for done, planned_write in enumerate(writes, start=1):
                if context.stop_requested:
                    journal.finish_run(run_id, "stopped")
                    return
                write_one(planned_write)
                context.advance(done)
            # Cada fase conta as suas unidades; a de Biblioteca lê os sidecars já gravados.
            context.begin_phase(PHASE_LIBRARY, done=0, total=len(moves))
            contents = sidecar_contents()
            for done, planned_move in enumerate(moves, start=1):
                if context.stop_requested:
                    journal.finish_run(run_id, "stopped")
                    return
                move_one(planned_move, contents)
                context.advance(done)
            journal.finish_run(run_id, "done")
        except Exception:
            journal.finish_run(run_id, "failed")
            raise

    return work


# --- conferir no digiKam -----------------------------------------------------------------------


class MissingTags(BaseModel):
    # O caminho relativo à Biblioteca.
    relative_path: str
    # As tags do sidecar que o digiKam não tem na mídia.
    tags: list[str]


class ApplyCheck(BaseModel):
    run_id: int
    # As mídias que a execução levou para a Biblioteca.
    checked: int
    # As que o digiKam já tem, com todas as tags do sidecar.
    ok: int
    # As que o digiKam ainda não viu (falta "Procurar itens novos" nele), pelo caminho relativo à
    # Biblioteca.
    not_found: list[str]
    # As que o digiKam tem, mas sem alguma tag do sidecar.
    missing_tags: list[MissingTags]


class NoApplyToCheckError(Exception):
    """Nenhuma execução de Aplicar vigente."""


def latest_applied_run(session: Session) -> JournalRun | None:
    """O último run `apply` terminado e não desfeito."""
    undone = select(JournalRun.undoes_run_id).where(
        JournalRun.undoes_run_id.is_not(None), JournalRun.status == "done"
    )
    return session.scalars(
        select(JournalRun)
        .where(
            JournalRun.kind == "apply",
            JournalRun.status != "running",
            JournalRun.id.not_in(undone),
        )
        .order_by(JournalRun.id.desc())
    ).first()


def moved_to_library(session: Session, run_id: int, library: str) -> list[str]:
    """Os caminhos que o run levou para dentro da Biblioteca."""
    destinations = session.scalars(
        select(JournalOperation.destination)
        .where(
            JournalOperation.run_id == run_id,
            JournalOperation.role == "media",
            JournalOperation.status == "done",
            JournalOperation.reverts_id.is_(None),
        )
        .order_by(JournalOperation.id)
    )
    return [destination for destination in destinations if is_within(destination, library)]


def check_applied(
    destinations: Sequence[str], runner: Runner, items: dict[str, tuple[str, ...]], library: str
) -> tuple[list[str], list[MissingTags], int]:
    """Cada mídia movida contra o que o digiKam tem (`items`: caminho normalizado -> tags). As
    tags esperadas são as do sidecar que foi com ela, e as listas devolvem o caminho relativo à
    Biblioteca."""
    sidecars = [
        path + SIDECAR_SUFFIX for path in destinations if os.path.isfile(path + SIDECAR_SUFFIX)
    ]
    expected = read_sidecars(runner, sidecars)
    not_found: list[str] = []
    missing: list[MissingTags] = []
    ok = 0
    for path in destinations:
        have = items.get(key_of(path))
        if have is None:
            not_found.append(os.path.relpath(path, library))
            continue
        content = expected.get(key_of(path + SIDECAR_SUFFIX))
        absent = [tag for tag in (content.tags if content else ()) if tag not in have]
        if absent:
            missing.append(MissingTags(relative_path=os.path.relpath(path, library), tags=absent))
        else:
            ok += 1
    return not_found, missing, ok
