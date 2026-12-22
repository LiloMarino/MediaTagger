"""O inventário do HD: registrar cada arquivo da pasta do HD, com a impressão digital de conteúdo
nas fotos e vídeos, retomando de onde parou, e o relatório da origem."""

import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import cast

from pydantic import BaseModel
from sqlalchemy import ColumnElement, delete, false, func, or_, select
from sqlalchemy.orm import InstrumentedAttribute, Session

from ..catalog import catalog_configured
from ..config import AppConfig
from ..inventory.ffmpeg import FFMPEG_MISSING_REASON
from ..inventory.fingerprint import describe_failure, fingerprint_file
from ..inventory.library import sync_library
from ..inventory.models import LibraryHash
from ..jobs import JobContext, Work
from ..media import MediaError
from ..mediafiles import MediaKind, relative_to_inbox
from ..state import StateDatabase, utc_now
from .models import HdFile, HdRound, HdWalkFailure
from .walk import HdCategory, HdSourceFile, WalkFailure, path_key, walk_hd

PHASE_HD = "Inventário do HD"
MEDIA_CATEGORIES: tuple[HdCategory, ...] = ("photo", "video")
CATEGORIES: tuple[HdCategory, ...] = ("photo", "video", "document", "other")
# Quantos arquivos que não são mídia vão numa mesma gravação: eles não são abertos, então gravar
# um por um só deixaria o percurso de um HD grande mais lento.
BATCH_SIZE = 500
DELETE_CHUNK = 500


class HdCategoryTotal(BaseModel):
    category: HdCategory
    count: int
    bytes: int


class HdExtensionTotal(BaseModel):
    # Em minúsculas, sem o ponto; vazia no arquivo sem extensão.
    extension: str
    count: int
    bytes: int


class HdMediaSummary(BaseModel):
    """As fotos e os vídeos do HD contra a Biblioteca."""

    total: int
    # A cópia exata de uma mídia da Biblioteca (o hash de conteúdo bate); `None` quando a última
    # rodada completa não comparou com a Biblioteca.
    in_library: int | None
    new: int | None
    # A mídia que não abriu, com o motivo.
    failed: int


class HdSummary(BaseModel):
    """O relatório da pasta do HD que está na configuração agora."""

    # Os quatro tipos sempre, nesta ordem: foto, vídeo, documento e outro.
    categories: list[HdCategoryTotal]
    # As extensões dos documentos e do resto, da que ocupa mais para a que ocupa menos.
    documents: list[HdExtensionTotal]
    others: list[HdExtensionTotal]
    media: HdMediaSummary
    # As pastas que não abriram, e os itens cujo `stat` falhou ao listar.
    failed_folders: int
    failed_entries: int
    # A última rodada completa desta pasta sincronizou os hashes da Biblioteca; `None` até a
    # primeira rodada completa da pasta.
    library_compared: bool | None
    finished_at: datetime | None
    # Há um inventário do HD rodando: a contagem ainda muda.
    running: bool


class HdFailure(BaseModel):
    path: str
    # O caminho a partir da pasta do HD.
    relative_path: str
    reason: str


class HdFailures(BaseModel):
    # As pastas que não abriram.
    folders: list[HdFailure]
    # As mídias que não abriram e os itens cujo `stat` falhou.
    files: list[HdFailure]


@dataclass(frozen=True)
class HdPlan:
    """O que a pasta do HD tem agora contra o que o estado já registrou."""

    root: str
    total: int
    pending: list[HdSourceFile]
    # Registrados que sumiram da pasta (ou ficaram numa pasta excluída).
    gone_paths: list[str]
    failures: list[WalkFailure]

    @property
    def done(self) -> int:
        return self.total - len(self.pending)


def _under(column: InstrumentedAttribute[str], root: str) -> ColumnElement[bool]:
    """O caminho é a própria pasta ou está dentro dela."""
    return or_(column == root, column.startswith(os.path.join(root, ""), autoescape=True))


def plan_hd(session: Session, root: str, excluded: list[str]) -> HdPlan:
    """Percorre o HD antes de processar: o total do progresso é conhecido na partida. Arquivo
    registrado com o mesmo tamanho, mtime e tipo fica como está, inclusive a mídia que não abriu;
    só volta para a fila o vídeo que esperava o FFmpeg."""
    root = os.path.normpath(root)
    walk = walk_hd(root, excluded)
    on_disk = {file.path: file for file in walk.files}

    pending: list[HdSourceFile] = []
    gone_paths: list[str] = []
    registered: set[str] = set()
    rows = session.execute(
        select(
            HdFile.path,
            HdFile.size,
            HdFile.mtime_ns,
            HdFile.category,
            HdFile.content_hash,
            HdFile.failure_reason,
        ).where(_under(HdFile.path, root))
    )
    for path, size, mtime_ns, category, content_hash, failure_reason in rows:
        file = on_disk.get(path)
        if file is None:
            gone_paths.append(path)
            continue
        registered.add(path)
        changed = (file.size, file.mtime_ns, file.category) != (size, mtime_ns, category)
        media = file.category in MEDIA_CATEGORIES
        unread = media and content_hash is None and failure_reason is None
        waiting_for_ffmpeg = media and failure_reason == FFMPEG_MISSING_REASON
        if changed or unread or waiting_for_ffmpeg:
            pending.append(file)
    pending.extend(file for file in walk.files if file.path not in registered)
    return HdPlan(root, len(walk.files), pending, gone_paths, walk.failures)


def _record_walk(database: StateDatabase, plan: HdPlan) -> None:
    """Tira os registros que sumiram e troca as falhas do percurso anterior desta pasta pelas de
    agora."""
    with database.session() as session:
        for start in range(0, len(plan.gone_paths), DELETE_CHUNK):
            chunk = plan.gone_paths[start : start + DELETE_CHUNK]
            session.execute(delete(HdFile).where(HdFile.path.in_(chunk)))
        session.execute(delete(HdWalkFailure).where(_under(HdWalkFailure.path, plan.root)))
        session.add_all(
            HdWalkFailure(path=failure.path, is_folder=failure.is_folder, reason=failure.reason)
            for failure in plan.failures
        )
        session.commit()


def _fill(row: HdFile, file: HdSourceFile) -> None:
    row.size = file.size
    row.mtime_ns = file.mtime_ns
    row.category = file.category
    row.extension = file.extension
    row.content_hash = row.phash = row.failure_reason = None


def _row_for(session: Session, path: str) -> HdFile:
    row = session.scalars(select(HdFile).where(HdFile.path == path)).first()
    if row is None:
        row = HdFile(path=path)
        session.add(row)
    return row


def record_files(database: StateDatabase, files: list[HdSourceFile]) -> None:
    """Registra numa gravação só os arquivos que não são mídia: eles não são abertos."""
    with database.session() as session:
        paths = [file.path for file in files]
        existing = {
            row.path: row for row in session.scalars(select(HdFile).where(HdFile.path.in_(paths)))
        }
        for file in files:
            row = existing.get(file.path)
            if row is None:
                row = HdFile(path=file.path)
                session.add(row)
            _fill(row, file)
        session.commit()


def process_media(database: StateDatabase, file: HdSourceFile) -> None:
    """Calcula só a impressão digital de conteúdo da foto ou do vídeo e grava assim que sai, ou o
    motivo de não ter aberto. Sem miniatura, sem hash do arquivo, sem data."""
    with database.session() as session:
        row = _row_for(session, file.path)
        _fill(row, file)
        try:
            fingerprint = fingerprint_file(Path(file.path), cast(MediaKind, file.category))
            row.content_hash = fingerprint.content_hash
            row.phash = fingerprint.phash
        except (MediaError, OSError) as error:
            row.failure_reason = describe_failure(error)
        session.commit()


def _inventory_files(context: JobContext, plan: HdPlan, database: StateDatabase) -> bool:
    """A fase dos arquivos: primeiro os que não são mídia, em lotes, depois cada mídia. `False`
    quando a parada chegou antes de a fila acabar."""
    context.begin_phase(PHASE_HD, done=plan.done, total=plan.total)
    _record_walk(database, plan)
    done = plan.done
    others = [file for file in plan.pending if file.category not in MEDIA_CATEGORIES]
    media = [file for file in plan.pending if file.category in MEDIA_CATEGORIES]
    for start in range(0, len(others), BATCH_SIZE):
        if context.stop_requested:
            return False
        batch = others[start : start + BATCH_SIZE]
        record_files(database, batch)
        done += len(batch)
        context.advance(done)
    for file in media:
        # A parada vale depois do arquivo em curso.
        if context.stop_requested:
            return False
        process_media(database, file)
        done += 1
        context.advance(done)
    return True


def _finish_round(database: StateDatabase, root: str, library_compared: bool) -> None:
    with database.session() as session:
        session.execute(delete(HdRound))
        session.add(HdRound(source=root, library_compared=library_compared, finished_at=utc_now()))
        session.commit()


def make_work(database: StateDatabase, plan: HdPlan, config: AppConfig) -> Work:
    """O trabalho do HD, em duas fases: os arquivos do HD e, com o banco do digiKam configurado
    (ou, sem o digiKam, com a Biblioteca), os hashes da Biblioteca. A rodada só conta como completa
    quando as duas terminam inteiras."""

    def work(context: JobContext) -> None:
        if not _inventory_files(context, plan, database):
            return
        library_compared = False
        if catalog_configured(config):
            if sync_library(database, context, config) is None:
                return
            library_compared = True
        _finish_round(database, plan.root, library_compared)

    return work


def _extension_totals(session: Session, root: str, category: HdCategory) -> list[HdExtensionTotal]:
    total_bytes = func.coalesce(func.sum(HdFile.size), 0)
    rows = session.execute(
        select(HdFile.extension, func.count(), total_bytes)
        .where(_under(HdFile.path, root), HdFile.category == category)
        .group_by(HdFile.extension)
        .order_by(total_bytes.desc(), HdFile.extension)
    )
    return [
        HdExtensionTotal(extension=extension, count=count, bytes=size)
        for extension, count, size in rows
    ]


def summarize(session: Session, source: str, *, running: bool) -> HdSummary:
    """As contagens só do que está dentro da pasta do HD de agora: o registro de uma pasta antiga
    fica no estado e fora da conta."""
    root = os.path.normpath(source) if source.strip() else ""
    inside = _under(HdFile.path, root) if root else false()

    by_category = {
        category: (count, size)
        for category, count, size in session.execute(
            select(HdFile.category, func.count(), func.coalesce(func.sum(HdFile.size), 0))
            .where(inside)
            .group_by(HdFile.category)
        )
    }

    def count(*conditions: ColumnElement[bool]) -> int:
        return session.scalar(select(func.count()).select_from(HdFile).where(*conditions)) or 0

    media = HdFile.category.in_(MEDIA_CATEGORIES)
    media_total = count(inside, media)
    failed = count(inside, media, HdFile.failure_reason.is_not(None))

    last_round = session.scalars(select(HdRound)).first()
    same_source = last_round is not None and root and path_key(last_round.source) == path_key(root)
    this_round = last_round if same_source else None
    in_library: int | None = None
    new: int | None = None
    if this_round is not None and this_round.library_compared:
        library_hashes = select(LibraryHash.content_hash).where(
            LibraryHash.failure_reason.is_(None), LibraryHash.content_hash.is_not(None)
        )
        read = HdFile.content_hash.is_not(None)
        in_library = count(inside, media, read, HdFile.content_hash.in_(library_hashes))
        new = count(inside, media, read) - in_library

    def walk_failures(is_folder: bool) -> int:
        if not root:
            return 0
        return (
            session.scalar(
                select(func.count())
                .select_from(HdWalkFailure)
                .where(_under(HdWalkFailure.path, root), HdWalkFailure.is_folder.is_(is_folder))
            )
            or 0
        )

    return HdSummary(
        categories=[
            HdCategoryTotal(
                category=category,
                count=by_category.get(category, (0, 0))[0],
                bytes=by_category.get(category, (0, 0))[1],
            )
            for category in CATEGORIES
        ],
        documents=_extension_totals(session, root, "document") if root else [],
        others=_extension_totals(session, root, "other") if root else [],
        media=HdMediaSummary(total=media_total, in_library=in_library, new=new, failed=failed),
        failed_folders=walk_failures(True),
        failed_entries=walk_failures(False),
        library_compared=this_round.library_compared if this_round else None,
        finished_at=this_round.finished_at if this_round else None,
        running=running,
    )


def list_failures(session: Session, source: str, limit: int) -> HdFailures:
    """As pastas que não abriram e os arquivos que não abriram, dentro da pasta do HD de agora."""
    if not source.strip():
        return HdFailures(folders=[], files=[])
    root = os.path.normpath(source)

    def failure(path: str, reason: str) -> HdFailure:
        return HdFailure(path=path, relative_path=relative_to_inbox(path, root), reason=reason)

    folders = session.execute(
        select(HdWalkFailure.path, HdWalkFailure.reason)
        .where(_under(HdWalkFailure.path, root), HdWalkFailure.is_folder.is_(True))
        .order_by(HdWalkFailure.path)
        .limit(limit)
    )
    entries = session.execute(
        select(HdWalkFailure.path, HdWalkFailure.reason)
        .where(_under(HdWalkFailure.path, root), HdWalkFailure.is_folder.is_(False))
        .order_by(HdWalkFailure.path)
        .limit(limit)
    )
    media = session.execute(
        select(HdFile.path, HdFile.failure_reason)
        .where(_under(HdFile.path, root), HdFile.failure_reason.is_not(None))
        .order_by(HdFile.path)
        .limit(limit)
    )
    files = sorted(
        [failure(path, reason) for path, reason in entries]
        + [failure(path, cast(str, reason)) for path, reason in media],
        key=lambda item: item.path,
    )[:limit]
    return HdFailures(folders=[failure(path, reason) for path, reason in folders], files=files)
