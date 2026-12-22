"""A prévia e a execução de aplicar a revisão: gravar as tags aprovadas nos sidecars e levar cada
mídia aprovada para a Biblioteca (ou, quando a Biblioteca já tem a mesma mídia, para a
lixeira)."""

import hashlib
import json
import os
import re
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import AppConfig
from ..inventory.models import InventoryItem
from ..inventory.service import mark_moved
from ..jobs import JobContext, Work
from ..journal import SIDECAR_SUFFIX, Journal, JournalOperation, JournalRun, copy_atomically
from ..mediafiles import relative_to_inbox
from ..moves import Collision, collision_of, sha256_of
from ..review.service import approved_photos
from ..similarity.learning import follow_move, forget
from ..state import StateDatabase
from ..trash.service import send_to_trash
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


def is_within(path: str, folder: str) -> bool:
    """`path` é `folder` ou está dentro dele, comparados sem diferença de caixa e com os links
    resolvidos."""
    try:
        normalized = [os.path.normcase(os.path.realpath(item)) for item in (path, folder)]
        return os.path.commonpath(normalized) == normalized[1]
    except ValueError:
        return False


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
    # O destino tem o mesmo conteúdo (a mídia vai para a lixeira) ou outro (fica na entrada).
    same_content: bool


class FolderCount(BaseModel):
    # A pasta relativa à Biblioteca: `2024` ou `2024/Natal`.
    folder: str
    # Quantas aprovadas vão para essa pasta.
    media_count: int


class LibraryPreview(BaseModel):
    library_folder: str
    # As fotos aprovadas na revisão.
    approved: int
    # Aprovadas sem data de captura: sem ela não há pasta do ano, e ficam na entrada.
    without_date: int
    # As que chegam à pasta do ano: aprovadas sem colisão de nome.
    to_library: int
    years: list[YearCount]
    # Sem o digiKam, as pastas de destino (o ano e, com tag de evento, o evento); vazio com ele.
    folders: list[FolderCount]
    collisions: list[NameCollision]


class ApplyPreview(BaseModel):
    sidecars: SidecarPreview
    library: LibraryPreview
    # Quantas fotos distintas a execução toca: as que ganham sidecar e as que de fato se movem
    # (a pasta do ano ou a lixeira).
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
    # O caminho relativo à entrada, que a mídia mantém dentro da lixeira.
    relative: str
    # O destino na Biblioteca: a pasta do ano e, sem o digiKam, a do evento.
    destination: str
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
    # O ano de cada aprovada, na ordem de `approved`.
    years: list[int]
    # Aprovadas sem data de captura: não entram em `approved`.
    without_date: int


def _fingerprint(
    audited: Sequence[tuple[str, tuple[str, ...], str | None]],
    without_tags: Sequence[str],
    new_tags: Sequence[str],
    moves: Sequence[PlannedMove],
    library_folder: str,
) -> str:
    content = {
        "media": [[path, list(tags), sha] for path, tags, sha in audited],
        "without_tags": list(without_tags),
        "new_tags": list(new_tags),
        "moves": [[move.path, move.destination, list(move.tags), move.collision] for move in moves],
        "library_folder": library_folder,
    }
    return hashlib.sha256(
        json.dumps(content, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


# O que o nome de uma pasta não pode ter no Windows: os caracteres reservados e os de controle.
_FORBIDDEN_IN_FOLDER = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_FOLDER_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{number}" for number in range(1, 10)}
    | {f"LPT{number}" for number in range(1, 10)}
)
MAX_FOLDER_NAME = 100


def folder_name(name: str) -> str:
    """O nome de uma tag como nome de pasta válido no Windows: os caracteres proibidos viram `_`,
    o ponto e o espaço do fim saem, e o nome reservado (`CON`, `NUL`, `COM1`…) ganha um `_`. Vazio
    quando não sobra nada."""
    cleaned = _FORBIDDEN_IN_FOLDER.sub("_", name).strip()
    cleaned = cleaned[:MAX_FOLDER_NAME].rstrip(" .")
    if cleaned.split(".")[0].upper() in _RESERVED_FOLDER_NAMES:
        cleaned += "_"
    return cleaned


def event_folder(tags: Sequence[str], events_branch: str | None) -> str | None:
    """A pasta do evento: o último nível da primeira tag abaixo do ramo de eventos, como nome de
    pasta. `None` sem ramo, sem tag do ramo ou quando o nome não vira pasta."""
    if not events_branch:
        return None
    prefix = events_branch + "/"
    for tag in tags:
        if tag.startswith(prefix):
            name = folder_name(tag.rsplit("/", 1)[-1])
            if name:
                return name
    return None


def destination_folder(
    library: str, year: int, tags: Sequence[str], events_branch: str | None
) -> str:
    """`Biblioteca/<ano>/<evento>` quando há ramo de eventos e a mídia tem tag dele;
    `Biblioteca/<ano>` quando não."""
    year_folder = os.path.join(library, str(year))
    event = event_folder(tags, events_branch)
    return year_folder if event is None else os.path.join(year_folder, event)


def _plan_moves(
    session: Session,
    config: AppConfig,
    approved_tags: dict[int, tuple[str, ...]],
    events_branch: str | None,
) -> MovePlan:
    """As mídias aprovadas, com o destino na pasta do ano (e, com `events_branch`, na do evento)
    e a colisão de nome que já existe nele."""
    inbox = config.paths.inbox
    library = os.path.normpath(config.paths.library)
    rows = {
        item_id: (path, taken_at)
        for item_id, path, taken_at in session.execute(
            select(InventoryItem.id, InventoryItem.path, InventoryItem.taken_at).where(
                InventoryItem.id.in_(list(approved_tags))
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
        folder = destination_folder(library, taken_at.year, tags, events_branch)
        destination = os.path.join(folder, os.path.basename(path))
        approved_moves.append(
            PlannedMove(
                item_id,
                path,
                relative_to_inbox(path, inbox),
                destination,
                tags,
                collision_of(path, destination),
            )
        )
        years.append(taken_at.year)
    return MovePlan(approved_moves, years, without_date)


def _moves_for_real(move: PlannedMove) -> bool:
    """A mídia sai da entrada: sem colisão, ou com a mesma foto já no destino, caso em que ela vai
    para a lixeira."""
    return move.collision != "different_content"


def build_plan(
    session: Session,
    runner: Runner,
    config: AppConfig,
    library_tags: Sequence[str],
    *,
    event_folders: bool = False,
    events_branch: str | None = None,
) -> ApplyPlan:
    """O que aplicar a revisão faz agora. Das fotos aprovadas com tag: as tags que o sidecar
    existente ainda não tem (o `XMP-digiKam:TagsList`, o campo de onde o digiKam lê as tags). De
    toda mídia decidida: o destino e a colisão de nome que já existe nele. Com `event_folders` (o
    modo sem o digiKam), a mídia com tag do `events_branch` vai para a pasta do evento dentro da do
    ano."""
    if not config.paths.inbox.strip():
        raise ApplyConfigError("Escolha a pasta de entrada na tela Entrada.")
    if not config.paths.library.strip():
        raise ApplyConfigError("Escolha a Biblioteca na tela Entrada.")
    approved = approved_photos(session)
    known = set(library_tags)
    tagged = [photo for photo in approved if photo.tags]
    without_tags = [photo.path for photo in approved if not photo.tags]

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
        approved=len(approved),
        to_create=to_create,
        to_update=to_update,
        already_complete=already_complete,
        without_tags=len(without_tags),
        tags=tags,
    )

    move_plan = _plan_moves(
        session,
        config,
        {photo.item_id: tuple(photo.tags) for photo in approved},
        events_branch if event_folders else None,
    )
    moves = move_plan.approved
    library_folder = os.path.normpath(config.paths.library)
    year_counts: dict[int, int] = {}
    folder_counts: dict[str, int] = {}
    for move, year in zip(move_plan.approved, move_plan.years, strict=True):
        if move.collision is None:
            year_counts[year] = year_counts.get(year, 0) + 1
            folder = os.path.relpath(os.path.dirname(move.destination), library_folder)
            folder_counts[folder] = folder_counts.get(folder, 0) + 1
    collisions = [
        NameCollision(
            path=move.path,
            relative=move.relative,
            destination=move.destination,
            same_content=move.collision == "same_content",
        )
        for move in moves
        if move.collision is not None
    ]
    library_preview = LibraryPreview(
        library_folder=library_folder,
        approved=len(approved),
        without_date=move_plan.without_date,
        to_library=sum(year_counts.values()),
        years=[
            YearCount(year=year, media_count=count) for year, count in sorted(year_counts.items())
        ],
        folders=(
            [
                FolderCount(folder=folder, media_count=count)
                for folder, count in sorted(folder_counts.items())
            ]
            if event_folders
            else []
        ),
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
        fingerprint=_fingerprint(audited, without_tags, new_tags, moves, library_folder),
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
        destination = planned.destination
        if not os.path.isfile(path):
            journal.record_skip(
                run_id, "media", path, destination, "A mídia não está mais no lugar."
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
                    destination,
                    "Fica na entrada: o sidecar não tem todas as tags da revisão "
                    "(a gravação falhou ou foi pulada).",
                )
                return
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
        to_trash = collision == "same_content"
        if to_trash:
            # A mesma mídia já está na Biblioteca: esta cópia sai do fluxo, para a lixeira.
            result = send_to_trash(journal, run_id, path, planned.relative)
        else:
            result = journal.move_with_sidecar(run_id, path, destination)
        if result.status == "done":
            mark_moved(database, planned.item_id)
            # A mídia aprovada que entra na Biblioteca leva a linha do índice com ela; a que vai
            # para a lixeira sai do índice.
            if to_trash:
                forget(database, planned.item_id)
            else:
                follow_move(database, planned.item_id, destination)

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
