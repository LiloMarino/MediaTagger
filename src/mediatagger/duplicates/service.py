"""A prévia e a execução de mover as duplicatas que a Entrada marcou para a pasta de duplicatas."""

import hashlib
import json
import os
import sqlite3
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from ..config import AppConfig
from ..digikam.db import read_library
from ..inventory.models import DuplicateMark, InventoryItem, KeptDuplicate
from ..inventory.service import relative_to_inbox
from ..jobs import JobContext, Work
from ..journal import SIDECAR_SUFFIX, Journal
from ..mediafiles import MediaKind, media_kind
from ..state import StateDatabase


class DuplicatesFolderError(Exception):
    """A pasta de duplicatas não serve; a mensagem é o motivo que a tela mostra."""


class DuplicateMoveItem(BaseModel):
    item_id: int
    # O caminho completo na entrada e o relativo a ela (que se repete dentro da pasta de destino).
    path: str
    relative_path: str
    media_kind: MediaKind
    has_thumbnail: bool
    has_sidecar: bool
    original_path: str
    original_location: Literal["library", "inbox"]
    original_kind: MediaKind
    kind: Literal["exact", "perceptual"]
    # A distância de Hamming entre os pHashes; 0 na exata.
    distance: int
    destination: str
    # O nome já existe no destino: o arquivo fica na entrada e entra no relatório.
    name_exists: bool


class DuplicateMovePreview(BaseModel):
    destination_folder: str
    items: list[DuplicateMoveItem]
    # O SHA-256 do conteúdo da prévia, pasta de destino incluída: o servidor confere que o que
    # vai ser movido é o que a pessoa viu.
    fingerprint: str


class DuplicatesPreviewChanged(BaseModel):
    """A resposta 409 da execução quando a prévia mudou: a nova vem junto."""

    detail: str
    preview: DuplicateMovePreview


def _nested(first: str, second: str) -> bool:
    """`first` é `second` ou está dentro dele."""
    try:
        return os.path.commonpath([first, second]) == second
    except ValueError:
        return False


def _overlap(first: str, second: str) -> bool:
    return _nested(first, second) or _nested(second, first)


def _normalized(path: str) -> str:
    return os.path.normcase(os.path.realpath(path))


def _collection_roots(database: str) -> list[str]:
    try:
        library = read_library(Path(database), with_items=False)
    except (sqlite3.Error, OSError) as error:
        raise DuplicatesFolderError(
            f"Não foi possível ler o banco do digiKam para conferir a pasta de duplicatas: {error}."
        ) from error
    return [str(root.path) for root in library.roots if root.path is not None]


def resolve_destination_folder(config: AppConfig) -> str:
    """A pasta de duplicatas da configuração, conferida: fora da entrada, da Biblioteca e de
    toda raiz da coleção do digiKam (a pasta e as outras não se contêm)."""
    configured = config.paths.duplicates.strip()
    if not configured:
        raise DuplicatesFolderError("Escolha a pasta de duplicatas na Configuração.")
    folder = os.path.normpath(configured)
    target = _normalized(folder)

    protected = [("a pasta de entrada", config.paths.inbox), ("a Biblioteca", config.paths.library)]
    if config.digikam.database.strip():
        protected += [
            ("uma raiz da coleção do digiKam", root)
            for root in _collection_roots(config.digikam.database)
        ]
    for label, other in protected:
        if other.strip() and _overlap(target, _normalized(other)):
            raise DuplicatesFolderError(
                f"A pasta de duplicatas precisa ficar fora de {label}: ela não pode estar "
                "dentro dela nem conter ela."
            )
    return folder


def _fingerprint(folder: str, items: Sequence[DuplicateMoveItem]) -> str:
    content = {
        "destination_folder": folder,
        "items": [item.model_dump(mode="json") for item in items],
    }
    return hashlib.sha256(
        json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def build_preview(session: Session, config: AppConfig) -> DuplicateMovePreview:
    """Cada mídia marcada e presente na entrada, com o original e o destino dela."""
    inbox = config.paths.inbox
    folder = resolve_destination_folder(config)
    prefix = os.path.join(os.path.normpath(inbox), "")
    rows = session.execute(
        select(DuplicateMark, InventoryItem)
        .join(InventoryItem, InventoryItem.id == DuplicateMark.item_id)
        .where(
            InventoryItem.missing.is_(False),
            InventoryItem.path.startswith(prefix, autoescape=True),
        )
        .order_by(InventoryItem.path)
    )
    items: list[DuplicateMoveItem] = []
    for mark, item in rows:
        relative = relative_to_inbox(item.path, inbox)
        destination = os.path.join(folder, relative)
        items.append(
            DuplicateMoveItem(
                item_id=item.id,
                path=item.path,
                relative_path=relative,
                media_kind=media_kind(item.path),
                has_thumbnail=item.has_thumbnail,
                has_sidecar=os.path.isfile(item.path + SIDECAR_SUFFIX),
                original_path=mark.original_path,
                original_location="library" if mark.original_location == "library" else "inbox",
                original_kind=media_kind(mark.original_path),
                kind="exact" if mark.kind == "exact" else "perceptual",
                distance=mark.distance,
                destination=destination,
                name_exists=os.path.lexists(destination),
            )
        )
    return DuplicateMovePreview(
        destination_folder=folder, items=items, fingerprint=_fingerprint(folder, items)
    )


def _record_kept(database: StateDatabase, item_ids: Sequence[int]) -> None:
    """O item que estava na prévia e não foi marcado perde a marca e vira mantido, com o hash de
    conteúdo de agora."""
    if not item_ids:
        return
    with database.session() as session:
        hashes = {
            item_id: content_hash
            for item_id, content_hash in session.execute(
                select(InventoryItem.id, InventoryItem.content_hash).where(
                    InventoryItem.id.in_(item_ids)
                )
            )
        }
        existing = {
            kept.item_id: kept
            for kept in session.scalars(
                select(KeptDuplicate).where(KeptDuplicate.item_id.in_(item_ids))
            )
        }
        for item_id in item_ids:
            content_hash = hashes.get(item_id)
            if content_hash is None:
                continue
            if item_id in existing:
                existing[item_id].content_hash = content_hash
            else:
                session.add(KeptDuplicate(item_id=item_id, content_hash=content_hash))
        session.execute(delete(DuplicateMark).where(DuplicateMark.item_id.in_(item_ids)))
        session.commit()


def _mark_moved(database: StateDatabase, item_id: int) -> None:
    """A mídia que saiu da entrada fica ausente no inventário e perde a marca."""
    with database.session() as session:
        session.execute(
            update(InventoryItem).where(InventoryItem.id == item_id).values(missing=True)
        )
        session.execute(delete(DuplicateMark).where(DuplicateMark.item_id == item_id))
        session.commit()


def make_move_work(
    database: StateDatabase,
    run_id: int,
    folder: str,
    selected: Sequence[DuplicateMoveItem],
    kept_ids: Sequence[int],
) -> Work:
    """O trabalho da execução: lembra as desmarcadas e move cada mídia marcada, com o sidecar,
    pelo diário. A parada vale depois do arquivo em curso."""
    journal = Journal(database)

    def work(context: JobContext) -> None:
        done = 0
        try:
            _record_kept(database, kept_ids)
            os.makedirs(folder, exist_ok=True)
            for item in selected:
                if context.stop_requested:
                    journal.finish_run(run_id, "stopped")
                    return
                result = journal.move_with_sidecar(run_id, item.path, item.destination)
                if result.status == "done":
                    _mark_moved(database, item.item_id)
                done += 1
                context.advance(done)
            journal.finish_run(run_id, "done")
        except Exception:
            journal.finish_run(run_id, "failed")
            raise

    return work
