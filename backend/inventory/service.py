"""Percorrer uma pasta de origem e registrar cada arquivo no estado, retomando de onde parou."""

import io
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import cast

from PIL import Image
from pydantic import BaseModel
from sqlalchemy import ColumnElement, delete, func, select, update
from sqlalchemy.orm import Session

from ..catalog import catalog_configured
from ..config import AppConfig
from ..jobs import JobContext, Work
from ..media import MediaError
from ..mediafiles import MediaKind, SourceFile, iter_source_files, relative_to_inbox
from ..moves import sha256_of
from ..state import StateDatabase
from .cleanup import remark
from .dates import DateSource, resolve_date
from .duplicates import (
    PHASE_DUPLICATES,
    DuplicateSummary,
    prune_groups,
    refresh_groups,
    summarize_duplicates,
)
from .fingerprint import describe_failure, fingerprint_image, fingerprint_video
from .library import sync_library
from .models import DuplicateMember, InventoryItem
from .photo import decode_photo, make_thumbnail
from .signals import sharpness_of
from .thumbnails import thumbnail_path, write_thumbnail
from .video import middle_frame, read_video_info

PHASE_INVENTORY = "Inventário da entrada"


class InventoryItemInfo(BaseModel):
    id: int
    path: str
    # O caminho a partir da pasta de entrada; fora dela, o caminho inteiro.
    relative_path: str
    size: int
    kind: MediaKind
    date_source: DateSource | None
    duration_seconds: float | None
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
    # As marcas de duplicata da última rodada completa; `None` até a primeira.
    duplicates: DuplicateSummary | None


def item_info(item: InventoryItem, inbox: str) -> InventoryItemInfo:
    return InventoryItemInfo(
        id=item.id,
        path=item.path,
        relative_path=relative_to_inbox(item.path, inbox),
        size=item.size,
        kind=cast(MediaKind, item.kind),
        date_source=cast(DateSource | None, item.date_source),
        duration_seconds=item.duration_seconds,
        has_thumbnail=item.has_thumbnail,
        failure_reason=item.failure_reason,
    )


@dataclass(frozen=True)
class PendingFile:
    """Um arquivo a processar: novo (`item_id` vazio), registrado com tamanho ou mtime novo, ou
    mídia registrada que segue sem hash de conteúdo."""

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
    registrado com o mesmo tamanho e mtime só volta para a fila se é mídia sem hash de conteúdo
    (a leitura anterior falhou, ou ele foi registrado antes de o hash existir)."""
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
            InventoryItem.content_hash,
        ).where(InventoryItem.path.startswith(prefix, autoescape=True))
    )
    for item_id, path, size, mtime_ns, missing, content_hash in rows:
        file = on_disk.get(path)
        if file is None:
            if not missing:
                gone_ids.append(item_id)
            continue
        registered.add(path)
        unhashed_media = file.kind != "other" and content_hash is None
        if (file.size, file.mtime_ns) != (size, mtime_ns) or unhashed_media:
            pending.append(PendingFile(file, item_id))
        elif missing:
            back_ids.append(item_id)
    pending.extend(PendingFile(file, None) for file in files if file.path not in registered)
    return InventoryPlan(len(files), pending, gone_ids, back_ids)


def _read_video(item: InventoryItem, file: SourceFile) -> datetime | None:
    """Hash do arquivo, impressão digital dos pacotes, duração e a miniatura do quadro do meio, que
    também dá a nitidez; devolve o `creation_time` do contêiner."""
    path = Path(file.path)
    item.sha256 = sha256_of(file.path)
    item.content_hash = fingerprint_video(path).content_hash
    info = read_video_info(path)
    item.duration_seconds = info.duration_seconds
    frame = middle_frame(path, info.duration_seconds)
    with Image.open(io.BytesIO(frame)) as image:
        image.load()
        thumbnail = make_thumbnail(image)
    write_thumbnail(thumbnail_path(item.id), thumbnail)
    item.has_thumbnail = True
    item.sharpness = sharpness_of(thumbnail)
    return info.created_at


def _read_photo(item: InventoryItem, file: SourceFile) -> datetime | None:
    """Hash do arquivo, impressão digital e miniatura da mesma decodificação, com os sinais da
    Limpeza que saem dela; devolve a data do EXIF."""
    item.sha256 = sha256_of(file.path)
    decoded = decode_photo(Path(file.path))
    fingerprint = fingerprint_image(decoded.image)
    item.content_hash = fingerprint.content_hash
    item.phash = fingerprint.phash
    item.width = fingerprint.width
    item.height = fingerprint.height
    thumbnail = make_thumbnail(decoded.image)
    write_thumbnail(thumbnail_path(item.id), thumbnail)
    item.has_thumbnail = True
    # Os sinais da Limpeza saem da miniatura que acabou de ser gravada.
    item.sharpness = sharpness_of(thumbnail)
    item.has_camera_data = decoded.has_camera_data
    return decoded.exif_date


def _read_media(item: InventoryItem, file: SourceFile) -> tuple[datetime | None, datetime | None]:
    """Lê a mídia por inteiro e devolve a data que o próprio arquivo grava, como `(exif,
    contêiner)`: a foto traz a primeira e o vídeo, a segunda. O que não deu para ler vira
    `failure_reason` e o inventário segue."""
    try:
        if file.kind == "video":
            return None, _read_video(item, file)
        return _read_photo(item, file), None
    except (MediaError, OSError) as error:
        item.failure_reason = describe_failure(error)
    return None, None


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
        item.content_hash = item.phash = None
        item.width = item.height = None
        item.duration_seconds = None
        item.taken_at = None
        item.date_source = None
        item.has_thumbnail = False
        item.sharpness = item.has_camera_data = None
        item.cleanup_reason = item.cleanup_decision = None
        item.failure_reason = None
        session.flush()
        thumbnail_path(item.id).unlink(missing_ok=True)

        if file.kind != "other":
            exif_date, container_date = _read_media(item, file)
            taken = resolve_date(
                os.path.basename(file.path), file.mtime_ns, exif_date, container_date
            )
            item.taken_at = taken.value
            item.date_source = taken.source
        session.commit()


def mark_moved(database: StateDatabase, item_id: int) -> None:
    """A mídia que saiu da entrada fica ausente no inventário e deixa o grupo de duplicatas; o
    grupo que fica sem cópia para tirar sai também."""
    with database.session() as session:
        session.execute(
            update(InventoryItem).where(InventoryItem.id == item_id).values(missing=True)
        )
        session.execute(delete(DuplicateMember).where(DuplicateMember.item_id == item_id))
        prune_groups(session)
        session.commit()


def mark_present(database: StateDatabase, path: str) -> None:
    """A mídia que voltou para a entrada deixa de estar ausente no inventário."""
    with database.session() as session:
        session.execute(
            update(InventoryItem).where(InventoryItem.path == path).values(missing=False)
        )
        session.commit()


def _set_missing(database: StateDatabase, item_ids: list[int], missing: bool) -> None:
    if not item_ids:
        return
    with database.session() as session:
        session.execute(
            update(InventoryItem).where(InventoryItem.id.in_(item_ids)).values(missing=missing)
        )
        session.commit()


def _inventory_files(
    context: JobContext, plan: InventoryPlan, database: StateDatabase, config: AppConfig
) -> bool:
    """A fase 1: acerta os ausentes e processa a fila na ordem do percurso. `False` quando a
    parada chegou antes de a fila acabar. A pré-marcação da Limpeza se refaz ao sair, também numa
    parada: a foto registrada nunca fica sem ela."""
    context.begin_phase(PHASE_INVENTORY, done=plan.done, total=plan.total)
    _set_missing(database, plan.gone_ids, True)
    _set_missing(database, plan.back_ids, False)
    done = plan.done
    try:
        for pending in plan.pending:
            # A parada vale depois do arquivo em curso.
            if context.stop_requested:
                return False
            process_file(database, pending)
            done += 1
            context.advance(done)
    finally:
        remark(
            database,
            config.paths.inbox,
            config.cleanup.blur_limit,
            config.cleanup.min_side,
        )
    return True


def make_work(database: StateDatabase, plan: InventoryPlan, config: AppConfig) -> Work:
    """O trabalho da Entrada, em três fases: o inventário, os hashes da Biblioteca e as
    duplicatas. As marcas só saem quando as duas primeiras terminam inteiras: um trabalho parado
    antes disso deixa as marcas da rodada anterior como estão."""

    def work(context: JobContext) -> None:
        if not _inventory_files(context, plan, database, config):
            return
        library_paths = None
        if catalog_configured(config):
            library_paths = sync_library(database, context, config)
            if library_paths is None:
                return
        # A fase de marcação é uma unidade só, sem ponto de parada.
        context.begin_phase(PHASE_DUPLICATES, done=0, total=1)
        refresh_groups(
            database,
            config.paths.inbox,
            config.duplicates.phash_limit,
            compare_library=library_paths is not None,
            library_paths=library_paths,
            max_similarity=config.duplicates.max_similarity,
        )
        context.advance(1)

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
        duplicates=summarize_duplicates(session),
    )
