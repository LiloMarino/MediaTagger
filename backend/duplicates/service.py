"""A prévia e a execução de tirar as duplicatas que a Entrada marcou: elas vão para a lixeira."""

import hashlib
import json
import os
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..config import AppConfig
from ..inventory.models import DuplicateMark, InventoryItem, KeptDuplicate
from ..inventory.service import mark_moved, relative_to_inbox
from ..jobs import JobContext, Work
from ..journal import SIDECAR_SUFFIX, Journal
from ..mediafiles import MediaKind, media_kind
from ..state import StateDatabase
from ..trash.service import send_to_trash


class DuplicateMoveItem(BaseModel):
    item_id: int
    # O caminho completo na entrada e o relativo a ela (que se repete dentro da lixeira).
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


class DuplicateMovePreview(BaseModel):
    items: list[DuplicateMoveItem]
    # O SHA-256 do conteúdo da prévia: o servidor confere que o que vai para a lixeira é o que a
    # pessoa viu.
    fingerprint: str


class DuplicatesPreviewChanged(BaseModel):
    """A resposta 409 da execução quando a prévia mudou: a nova vem junto."""

    detail: str
    preview: DuplicateMovePreview


def _fingerprint(items: Sequence[DuplicateMoveItem]) -> str:
    content = [item.model_dump(mode="json") for item in items]
    return hashlib.sha256(
        json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def build_preview(session: Session, config: AppConfig) -> DuplicateMovePreview:
    """Cada mídia marcada e presente na entrada, com o original dela."""
    inbox = config.paths.inbox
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
            )
        )
    return DuplicateMovePreview(items=items, fingerprint=_fingerprint(items))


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


def make_move_work(
    database: StateDatabase,
    run_id: int,
    selected: Sequence[DuplicateMoveItem],
    kept_ids: Sequence[int],
) -> Work:
    """O trabalho da execução: lembra as desmarcadas e leva cada mídia marcada, com o sidecar, para
    a lixeira pelo diário. A parada vale depois do arquivo em curso."""
    journal = Journal(database)

    def work(context: JobContext) -> None:
        done = 0
        try:
            _record_kept(database, kept_ids)
            for item in selected:
                if context.stop_requested:
                    journal.finish_run(run_id, "stopped")
                    return
                result = send_to_trash(journal, run_id, item.path, item.relative_path)
                if result.status == "done":
                    mark_moved(database, item.item_id)
                done += 1
                context.advance(done)
            journal.finish_run(run_id, "done")
        except Exception:
            journal.finish_run(run_id, "failed")
            raise

    return work
