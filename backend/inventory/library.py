"""A fase "Hashes da Biblioteca": a impressão digital de cada foto e vídeo da coleção do digiKam
(ou, sem o digiKam, das pastas da Biblioteca), guardada no cache pelo caminho e refeita só no que
mudou. Cada foto ganha a miniatura na mesma decodificação da impressão digital."""

import os
import sqlite3
import stat
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..catalog import uses_digikam
from ..config import AppConfig
from ..digikam.db import read_library
from ..folders.catalog import list_media_files
from ..jobs import JobContext
from ..media import MediaError
from ..mediafiles import SourceFile
from ..state import StateDatabase
from .ffmpeg import FFMPEG_MISSING_REASON
from .fingerprint import (
    Fingerprint,
    describe_failure,
    fingerprint_image,
    fingerprint_video,
)
from .models import LibraryHash
from .photo import decode_photo
from .thumbnails import original_thumbnail_path, store_original_thumbnail

PHASE_LIBRARY = "Hashes da Biblioteca"
DELETE_CHUNK = 500


class LibraryReadError(Exception):
    """O banco do digiKam configurado (ou, sem ele, a pasta da Biblioteca) não pôde ser lido."""


@dataclass(frozen=True)
class LibraryListing:
    # Todo caminho de foto ou vídeo visível no banco do digiKam, exista ou não no disco (sem o
    # digiKam, o que a varredura da Biblioteca encontrou).
    listed: frozenset[str]
    # Os que existem no disco agora, com o tamanho e o mtime de agora.
    files: list[SourceFile]


def list_library_files(digikam_database: Path) -> LibraryListing:
    """Lê o banco do digiKam por snapshot, uma vez por rodada, e confere cada mídia no disco."""
    try:
        library = read_library(digikam_database)
    except (sqlite3.Error, OSError) as error:
        raise LibraryReadError(f"Não foi possível ler o banco do digiKam: {error}.") from error
    listed: set[str] = set()
    files: list[SourceFile] = []
    for item in library.items:
        path = os.path.normpath(item.path)
        listed.add(path)
        try:
            info = os.stat(path)
        except OSError:
            continue
        if stat.S_ISREG(info.st_mode):
            files.append(SourceFile(path, info.st_size, info.st_mtime_ns, item.kind))
    return LibraryListing(frozenset(listed), files)


def list_folder_files(library: str) -> LibraryListing:
    """Sem o digiKam: as fotos e os vídeos das pastas da Biblioteca, varridas a cada rodada. A
    Biblioteca que não está no disco (o HD desconectado) é um erro, não uma Biblioteca vazia: o
    cache dela fica como estava."""
    if not library.strip() or not os.path.isdir(library):
        raise LibraryReadError(f"A Biblioteca não foi encontrada: {library}.")
    files = list_media_files(library)
    return LibraryListing(frozenset(file.path for file in files), files)


def library_listing(config: AppConfig) -> LibraryListing:
    """A listagem da Biblioteca conforme o modo: o banco do digiKam ou as pastas."""
    if uses_digikam(config):
        return list_library_files(Path(config.digikam.database))
    return list_folder_files(config.paths.library)


def plan_library(session: Session, listing: LibraryListing) -> list[SourceFile]:
    """Apaga do cache o caminho que saiu da Biblioteca e devolve o que precisa ser calculado:
    o arquivo novo, o de tamanho ou mtime diferentes, o vídeo que ficou sem FFmpeg e a foto lida
    cuja miniatura não está no disco."""
    cached = {
        path: (size, mtime_ns, content_hash, reason)
        for path, size, mtime_ns, content_hash, reason in session.execute(
            select(
                LibraryHash.path,
                LibraryHash.size,
                LibraryHash.mtime_ns,
                LibraryHash.content_hash,
                LibraryHash.failure_reason,
            )
        )
    }
    stale = [path for path in cached if path not in listing.listed]
    for start in range(0, len(stale), DELETE_CHUNK):
        session.execute(
            delete(LibraryHash).where(LibraryHash.path.in_(stale[start : start + DELETE_CHUNK]))
        )
    session.commit()

    pending: list[SourceFile] = []
    for file in listing.files:
        row = cached.get(file.path)
        changed = row is None or row[:2] != (file.size, file.mtime_ns)
        waiting_for_ffmpeg = row is not None and row[2] is None and row[3] == FFMPEG_MISSING_REASON
        without_thumbnail = (
            row is not None
            and file.kind == "photo"
            and row[3] is None
            and not original_thumbnail_path(file.path, file.size, file.mtime_ns).is_file()
        )
        if changed or waiting_for_ffmpeg or without_thumbnail:
            pending.append(file)
    return pending


def _fingerprint_and_thumbnail(file: SourceFile) -> Fingerprint:
    """A impressão digital do arquivo; na foto, a miniatura sai da mesma decodificação."""
    if file.kind == "video":
        return fingerprint_video(Path(file.path))
    decoded = decode_photo(Path(file.path))
    fingerprint = fingerprint_image(decoded.image)
    store_original_thumbnail(file.path, file.size, file.mtime_ns, decoded.image)
    return fingerprint


def process_library_file(database: StateDatabase, file: SourceFile) -> None:
    """Calcula a impressão digital do arquivo e grava o resultado, ou o motivo de não ter aberto."""
    with database.session() as session:
        row = session.scalars(select(LibraryHash).where(LibraryHash.path == file.path)).first()
        if row is None:
            row = LibraryHash(path=file.path)
            session.add(row)
        row.size = file.size
        row.mtime_ns = file.mtime_ns
        row.kind = file.kind
        row.content_hash = row.phash = row.failure_reason = None
        row.width = row.height = None
        try:
            fingerprint = _fingerprint_and_thumbnail(file)
            row.content_hash = fingerprint.content_hash
            row.phash = fingerprint.phash
            row.width = fingerprint.width
            row.height = fingerprint.height
        except (MediaError, OSError) as error:
            row.failure_reason = describe_failure(error)
        session.commit()


def sync_library(
    database: StateDatabase, context: JobContext, config: AppConfig
) -> frozenset[str] | None:
    """A fase inteira: devolve os caminhos da Biblioteca que existem no disco, ou `None` quando a
    parada chegou antes de a fase terminar."""
    context.begin_phase(PHASE_LIBRARY, done=0, total=0)
    listing = library_listing(config)
    with database.session() as session:
        pending = plan_library(session, listing)
    total = len(listing.files)
    done = total - len(pending)
    context.begin_phase(PHASE_LIBRARY, done=done, total=total)
    for file in pending:
        # A parada vale depois do arquivo em curso.
        if context.stop_requested:
            return None
        process_library_file(database, file)
        done += 1
        context.advance(done)
    return frozenset(file.path for file in listing.files)
