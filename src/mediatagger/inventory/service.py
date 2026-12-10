"""Percorrer uma pasta de origem e registrar cada arquivo no estado, retomando de onde parou."""

import hashlib
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import cast

from pydantic import BaseModel
from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.orm import Session

from ..config import state_dir
from ..jobs import JobContext, Work
from ..media import MediaError
from ..mediafiles import MediaKind, SourceFile, iter_source_files
from ..state import StateDatabase
from .dates import DateSource, resolve_date
from .models import InventoryItem
from .photo import read_photo

THUMBNAILS_DIR_NAME = "thumbnails"
HASH_CHUNK_BYTES = 1024 * 1024


class InventoryItemInfo(BaseModel):
    id: int
    path: str
    # O caminho a partir da pasta de entrada; fora dela, o caminho inteiro.
    relative_path: str
    size: int
    kind: MediaKind
    date_source: DateSource | None
    has_thumbnail: bool
    failure_reason: str | None


class InventorySummary(BaseModel):
    """As contagens das mídias que estão na entrada agora (as ausentes ficam fora)."""

    photos: int
    videos: int
    others: int
    # Mídia registrada com o motivo de não ter sido lida por inteiro.
    failed: int
    # Arquivos registrados que sumiram da pasta.
    missing: int
    # Há um inventário rodando: a contagem ainda muda.
    running: bool


def relative_to_inbox(path: str, inbox: str) -> str:
    try:
        return str(Path(path).relative_to(os.path.normpath(inbox)))
    except ValueError:
        return path


def item_info(item: InventoryItem, inbox: str) -> InventoryItemInfo:
    return InventoryItemInfo(
        id=item.id,
        path=item.path,
        relative_path=relative_to_inbox(item.path, inbox),
        size=item.size,
        kind=cast(MediaKind, item.kind),
        date_source=cast(DateSource | None, item.date_source),
        has_thumbnail=item.has_thumbnail,
        failure_reason=item.failure_reason,
    )


def thumbnails_dir() -> Path:
    path = state_dir() / THUMBNAILS_DIR_NAME
    path.mkdir(exist_ok=True)
    return path


def thumbnail_path(item_id: int) -> Path:
    return thumbnails_dir() / f"{item_id}.webp"


def sha256_of(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        while chunk := file.read(HASH_CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class PendingFile:
    """Um arquivo a processar: novo (`item_id` vazio) ou registrado com tamanho ou mtime novo."""

    file: SourceFile
    item_id: int | None


@dataclass(frozen=True)
class InventoryPlan:
    """O que a pasta tem agora contra o que o estado já registrou."""

    total: int
    pending: list[PendingFile]
    # Registrados que sumiram da pasta, e ausentes que voltaram do mesmo jeito que estavam.
    gone_ids: list[int]
    back_ids: list[int]

    @property
    def done(self) -> int:
        return self.total - len(self.pending)


def plan_inventory(session: Session, root: str) -> InventoryPlan:
    """Percorre a pasta antes de processar: o total do progresso é conhecido na partida. Arquivo
    registrado com o mesmo tamanho e mtime não volta para a fila."""
    root = os.path.normpath(root)
    files = list(iter_source_files(root))
    on_disk = {file.path: file for file in files}
    prefix = os.path.join(root, "")

    pending: list[PendingFile] = []
    gone_ids: list[int] = []
    back_ids: list[int] = []
    registered: set[str] = set()
    rows = session.execute(
        select(
            InventoryItem.id,
            InventoryItem.path,
            InventoryItem.size,
            InventoryItem.mtime_ns,
            InventoryItem.missing,
        ).where(InventoryItem.path.startswith(prefix, autoescape=True))
    )
    for item_id, path, size, mtime_ns, missing in rows:
        file = on_disk.get(path)
        if file is None:
            if not missing:
                gone_ids.append(item_id)
            continue
        registered.add(path)
        if (file.size, file.mtime_ns) != (size, mtime_ns):
            pending.append(PendingFile(file, item_id))
        elif missing:
            back_ids.append(item_id)
    pending.extend(PendingFile(file, None) for file in files if file.path not in registered)
    return InventoryPlan(len(files), pending, gone_ids, back_ids)


def _read_media(item: InventoryItem, file: SourceFile) -> datetime | None:
    """Calcula o hash e, na foto, gera a miniatura; devolve a data do EXIF. O que não deu para
    ler vira `failure_reason` e o inventário segue."""
    try:
        item.sha256 = sha256_of(file.path)
        if file.kind != "photo":
            return None
        reading = read_photo(Path(file.path))
        _write_thumbnail(item.id, reading.thumbnail_webp)
        item.has_thumbnail = True
        return reading.exif_date
    except MediaError as error:
        item.failure_reason = str(error)
    except OSError as error:
        item.failure_reason = f"Não foi possível ler o arquivo: {error.strerror or error}."
    return None


def _write_thumbnail(item_id: int, content: bytes) -> None:
    target = thumbnail_path(item_id)
    temporary = target.with_suffix(".webp.tmp")
    temporary.write_bytes(content)
    os.replace(temporary, target)


def process_file(database: StateDatabase, pending: PendingFile) -> None:
    """Registra o arquivo e grava assim que ele sai."""
    file = pending.file
    with database.session() as session:
        item = session.get(InventoryItem, pending.item_id) if pending.item_id is not None else None
        if item is None:
            item = InventoryItem(path=file.path)
            session.add(item)
        item.size = file.size
        item.mtime_ns = file.mtime_ns
        item.kind = file.kind
        item.missing = False
        item.sha256 = None
        item.taken_at = None
        item.date_source = None
        item.has_thumbnail = False
        item.failure_reason = None
        session.flush()
        thumbnail_path(item.id).unlink(missing_ok=True)

        if file.kind != "other":
            exif_date = _read_media(item, file)
            taken = resolve_date(os.path.basename(file.path), file.mtime_ns, exif_date)
            item.taken_at = taken.value
            item.date_source = taken.source
        session.commit()


def _set_missing(database: StateDatabase, item_ids: list[int], missing: bool) -> None:
    if not item_ids:
        return
    with database.session() as session:
        session.execute(
            update(InventoryItem).where(InventoryItem.id.in_(item_ids)).values(missing=missing)
        )
        session.commit()


def make_work(database: StateDatabase, plan: InventoryPlan) -> Work:
    """O trabalho: acerta os ausentes e processa a fila na ordem do percurso."""

    def work(context: JobContext) -> None:
        _set_missing(database, plan.gone_ids, True)
        _set_missing(database, plan.back_ids, False)
        done = plan.done
        for pending in plan.pending:
            # A parada vale depois do arquivo em curso.
            if context.stop_requested:
                return
            process_file(database, pending)
            done += 1
            context.advance(done)

    return work


def summarize(session: Session, *, running: bool) -> InventorySummary:
    present = session.execute(
        select(InventoryItem.kind, func.count())
        .where(InventoryItem.missing.is_(False))
        .group_by(InventoryItem.kind)
    )
    by_kind = {kind: count for kind, count in present}

    def count(*conditions: ColumnElement[bool]) -> int:
        return (
            session.scalar(select(func.count()).select_from(InventoryItem).where(*conditions)) or 0
        )

    return InventorySummary(
        photos=by_kind.get("photo", 0),
        videos=by_kind.get("video", 0),
        others=by_kind.get("other", 0),
        failed=count(InventoryItem.missing.is_(False), InventoryItem.failure_reason.is_not(None)),
        missing=count(InventoryItem.missing.is_(True)),
        running=running,
    )
