"""A lixeira do app (D12): a pasta `trash/<execução>/<caminho relativo>` na pasta de dados, o que
há nela lido do diário, a restauração e o esvaziamento.

A lixeira é a pasta, e o diário diz de onde cada arquivo veio: uma operação `done` cujo destino
está dentro dela, que nenhuma volta concluída (restauração, desfazer ou apagamento) já desfez e
cujo arquivo ainda existe é um arquivo da lixeira."""

import hashlib
import json
import os
import stat
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import state_dir
from ..inventory.models import InventoryItem
from ..inventory.video import read_video_info
from ..jobs import JobContext, Work
from ..journal import (
    SIDECAR_SUFFIX,
    Journal,
    JournalOperation,
    JournalRun,
    RunKind,
    UndoStep,
    classify_undo,
)
from ..media import MediaError
from ..mediafiles import MediaKind, media_kind
from ..moves import MoveResult
from ..state import StateDatabase

TRASH_DIR_NAME = "trash"


class RestoreError(Exception):
    """A restauração não pode ser montada; a mensagem é o motivo que a tela mostra."""


@dataclass(frozen=True)
class TrashedFile:
    operation_id: int
    # Onde o arquivo estava antes e onde está agora, dentro da lixeira.
    origin: str
    path: str
    size: int


@dataclass(frozen=True)
class TrashedMedia:
    """Uma mídia da lixeira e o sidecar que foi com ela, quando houve."""

    run_id: int
    run_kind: RunKind
    # O início da execução que mandou a mídia para a lixeira.
    trashed_at: datetime
    media: TrashedFile
    sidecar: TrashedFile | None

    @property
    def files(self) -> list[TrashedFile]:
        """Os arquivos na ordem do diário: o sidecar chegou antes da mídia."""
        return [self.media] if self.sidecar is None else [self.sidecar, self.media]


def trash_dir() -> Path:
    return state_dir() / TRASH_DIR_NAME


def trash_destination(run_id: int, relative: str) -> str:
    """Onde a mídia de `relative` (o caminho relativo à entrada) fica na lixeira ao sair na
    execução `run_id`."""
    return os.path.join(str(trash_dir()), str(run_id), relative)


def send_to_trash(journal: Journal, run_id: int, source: str, relative: str) -> MoveResult:
    """Leva a mídia, com o sidecar, para a lixeira pelo diário: o sidecar chega antes da mídia."""
    return journal.move_with_sidecar(run_id, source, trash_destination(run_id, relative))


def list_trash(session: Session) -> list[TrashedMedia]:
    """As mídias que estão na lixeira agora, da execução mais nova para a mais antiga."""
    prefix = os.path.join(str(trash_dir()), "")
    reverted = select(JournalOperation.reverts_id).where(
        JournalOperation.reverts_id.is_not(None), JournalOperation.status == "done"
    )
    rows = session.execute(
        select(JournalOperation, JournalRun)
        .join(JournalRun, JournalRun.id == JournalOperation.run_id)
        .where(
            JournalOperation.role.in_(("media", "sidecar")),
            JournalOperation.status == "done",
            JournalOperation.reverts_id.is_(None),
            JournalOperation.destination.startswith(prefix, autoescape=True),
            JournalOperation.id.not_in(reverted),
        )
        .order_by(JournalOperation.id)
    ).all()

    sidecars: dict[tuple[int, str], TrashedFile] = {}
    media_rows: list[tuple[TrashedFile, JournalRun]] = []
    for operation, run in rows:
        file = _file_of(operation)
        if file is None:
            continue
        if operation.role == "sidecar":
            sidecars[run.id, operation.source] = file
        else:
            media_rows.append((file, run))
    trashed = [
        TrashedMedia(
            run_id=run.id,
            run_kind=run.kind,  # type: ignore[arg-type]
            trashed_at=run.started_at,
            media=media,
            sidecar=sidecars.get((run.id, media.origin + SIDECAR_SUFFIX)),
        )
        for media, run in media_rows
    ]
    trashed.sort(key=lambda entry: (-entry.run_id, entry.media.origin))
    return trashed


def _file_of(operation: JournalOperation) -> TrashedFile | None:
    """O arquivo da operação como está no disco agora, ou None se ele saiu da lixeira. Uma
    restauração ou um esvaziamento pode estar tirando arquivos dela enquanto a lista é montada,
    então existir e ter tamanho saem da mesma leitura."""
    try:
        info = os.stat(operation.destination)
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode):
        return None
    return TrashedFile(operation.id, operation.source, operation.destination, info.st_size)


class TrashItemInfo(BaseModel):
    # O id da operação do diário que levou a mídia para a lixeira.
    operation_id: int
    origin_path: str
    media_kind: MediaKind
    has_sidecar: bool
    size_bytes: int
    # A duração do vídeo em segundos; vazia numa foto e num vídeo cuja duração não se lê.
    duration_seconds: float | None


class TrashGroupInfo(BaseModel):
    """O que uma execução mandou para a lixeira."""

    run_id: int
    run_kind: RunKind
    trashed_at: datetime
    items: list[TrashItemInfo]
    size_bytes: int


class TrashContents(BaseModel):
    groups: list[TrashGroupInfo]
    # As mídias e o espaço que a lixeira ocupa, sidecars incluídos.
    media: int
    size_bytes: int


@lru_cache(maxsize=4096)
def _probed_duration(path: str, size: int) -> float | None:
    """A duração lida do arquivo da lixeira; `size` na chave refaz a leitura de um arquivo que
    mudou."""
    try:
        return read_video_info(Path(path)).duration_seconds
    except (OSError, MediaError):
        return None


def video_durations(session: Session, entries: Sequence[TrashedMedia]) -> dict[int, float | None]:
    """A duração de cada vídeo de `entries`, pelo id da operação da mídia: a do inventário, na
    linha de mesmo caminho que a origem (ela sobrevive com `missing`), ou, na falta dela, a lida
    do arquivo da lixeira."""
    videos = [entry for entry in entries if media_kind(entry.media.origin) == "video"]
    stored: dict[str, float | None] = {}
    # O SQLite limita o número de parâmetros de uma consulta: os caminhos vão em lotes.
    for start in range(0, len(videos), 500):
        origins = [entry.media.origin for entry in videos[start : start + 500]]
        rows = session.execute(
            select(InventoryItem.path, InventoryItem.duration_seconds).where(
                InventoryItem.path.in_(origins)
            )
        )
        stored.update((path, duration) for path, duration in rows)
    return {
        entry.media.operation_id: stored.get(entry.media.origin)
        or _probed_duration(entry.media.path, entry.media.size)
        for entry in videos
    }


def describe_trash(session: Session, entries: Sequence[TrashedMedia]) -> TrashContents:
    durations = video_durations(session, entries)
    groups: dict[int, TrashGroupInfo] = {}
    for entry in entries:
        size = sum(file.size for file in entry.files)
        group = groups.setdefault(
            entry.run_id,
            TrashGroupInfo(
                run_id=entry.run_id,
                run_kind=entry.run_kind,
                trashed_at=entry.trashed_at,
                items=[],
                size_bytes=0,
            ),
        )
        group.items.append(
            TrashItemInfo(
                operation_id=entry.media.operation_id,
                origin_path=entry.media.origin,
                media_kind=media_kind(entry.media.origin),
                has_sidecar=entry.sidecar is not None,
                size_bytes=size,
                duration_seconds=durations.get(entry.media.operation_id),
            )
        )
        group.size_bytes += size
    return TrashContents(
        groups=list(groups.values()),
        media=len(entries),
        size_bytes=sum(group.size_bytes for group in groups.values()),
    )


def _fingerprint(content: object) -> str:
    return hashlib.sha256(json.dumps(content, separators=(",", ":")).encode()).hexdigest()


# --- restaurar ---------------------------------------------------------------------------------


def plan_restore(session: Session, operation_ids: Sequence[int]) -> list[UndoStep]:
    """O que restaurar as mídias `operation_ids` faria agora: para cada uma, o sidecar e a mídia
    voltam do diário para a origem, com a ação que o disco pede."""
    by_id = {entry.media.operation_id: entry for entry in list_trash(session)}
    chosen = sorted(set(operation_ids))
    if not chosen:
        raise RestoreError("Escolha ao menos uma mídia para restaurar.")
    if any(operation_id not in by_id for operation_id in chosen):
        raise RestoreError("Há mídias que não estão mais na lixeira.")
    steps: list[UndoStep] = []
    for operation_id in chosen:
        for file in by_id[operation_id].files:
            operation = session.get(JournalOperation, file.operation_id)
            assert operation is not None
            steps.append(
                UndoStep(
                    operation.id,
                    operation.role,  # type: ignore[arg-type]
                    operation.source,
                    operation.destination,
                    operation.status,
                    classify_undo(operation.destination, operation.source),
                    operation.sha256,
                )
            )
    return steps


def restore_fingerprint(steps: Sequence[UndoStep]) -> str:
    """A impressão digital da prévia da restauração: cada operação e a ação dela."""
    return _fingerprint([[step.operation_id, step.action] for step in steps])


# --- esvaziar ----------------------------------------------------------------------------------


class EmptyPreview(BaseModel):
    # Os arquivos que o esvaziamento apaga, sidecars incluídos, e quantos deles são sidecars.
    files: int
    sidecars: int
    size_bytes: int
    # O SHA-256 do que será apagado: a execução confere que é o que a pessoa viu.
    fingerprint: str


def plan_empty(entries: Sequence[TrashedMedia]) -> tuple[EmptyPreview, list[TrashedFile]]:
    files = [file for entry in entries for file in entry.files]
    preview = EmptyPreview(
        files=len(files),
        sidecars=sum(1 for entry in entries if entry.sidecar is not None),
        size_bytes=sum(file.size for file in files),
        fingerprint=_fingerprint([[file.operation_id, file.size] for file in files]),
    )
    return preview, files


def make_empty_work(database: StateDatabase, run_id: int, files: Sequence[TrashedFile]) -> Work:
    """Apaga cada arquivo pelo diário e, no fim, tira as pastas que ficaram vazias na lixeira. A
    parada vale depois do arquivo em curso."""
    journal = Journal(database)

    def work(context: JobContext) -> None:
        try:
            for done, file in enumerate(files, start=1):
                if context.stop_requested:
                    journal.finish_run(run_id, "stopped")
                    return
                journal.purge(run_id, file.path, reverts_id=file.operation_id)
                context.advance(done)
            _remove_empty_folders(trash_dir())
            journal.finish_run(run_id, "done")
        except Exception:
            journal.finish_run(run_id, "failed")
            raise

    return work


def _remove_empty_folders(root: Path) -> None:
    """Remove as subpastas vazias de `root`, das mais fundas para as mais rasas; `root` fica."""
    for folder, _, _ in os.walk(root, topdown=False):
        if Path(folder) != root:
            try:
                os.rmdir(folder)
            except OSError:
                continue
