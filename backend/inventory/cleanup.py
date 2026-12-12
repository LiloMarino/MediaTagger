"""O estado da Limpeza no inventário: as mídias (foto e vídeo) que a etapa considera, quais estão
marcadas para descarte e a pré-marcação refeita a partir dos sinais guardados."""

from typing import cast

from sqlalchemy import ColumnElement, and_, bindparam, or_, select, update

from ..mediafiles import MediaKind, relative_to_inbox
from ..state import StateDatabase
from .duplicates import marked_items
from .models import InventoryItem
from .signals import premark_reason

DISCARD = "discard"
KEEP = "keep"


def candidate_photos() -> list[ColumnElement[bool]]:
    """As mídias que a Limpeza mostra, fotos e vídeos: presentes, lidas por inteiro, com hash de
    conteúdo e fora das cópias marcadas como duplicata."""
    return [
        InventoryItem.kind.in_(("photo", "video")),
        InventoryItem.missing.is_(False),
        InventoryItem.failure_reason.is_(None),
        InventoryItem.content_hash.is_not(None),
        InventoryItem.id.not_in(marked_items()),
    ]


def marked_for_cleanup() -> ColumnElement[bool]:
    """A foto vai para o descarte: a pessoa decidiu descartar, ou não decidiu e a pré-marcação a
    sugere."""
    return or_(
        InventoryItem.cleanup_decision == DISCARD,
        and_(InventoryItem.cleanup_decision.is_(None), InventoryItem.cleanup_reason.is_not(None)),
    )


def not_marked_for_cleanup() -> ColumnElement[bool]:
    """A foto segue o fluxo: a pessoa decidiu mantê-la, ou não decidiu e nada a sugere."""
    return or_(
        InventoryItem.cleanup_decision == KEEP,
        and_(InventoryItem.cleanup_decision.is_(None), InventoryItem.cleanup_reason.is_(None)),
    )


def remark(database: StateDatabase, inbox: str, blur_limit: float) -> int:
    """Refaz a pré-marcação de toda foto e vídeo registrados a partir dos sinais guardados, do
    caminho e do limite de agora; as decisões de quem usa ficam como estão. Devolve quantas mídias
    mudaram."""
    with database.session() as session:
        rows = session.execute(
            select(
                InventoryItem.id,
                InventoryItem.path,
                InventoryItem.kind,
                InventoryItem.sharpness,
                InventoryItem.has_camera_data,
                InventoryItem.cleanup_reason,
            ).where(InventoryItem.kind.in_(("photo", "video")))
        ).all()
        changes = []
        for item_id, path, kind, sharpness, has_camera_data, current in rows:
            reason = premark_reason(
                relative_to_inbox(path, inbox),
                kind=cast(MediaKind, kind),
                sharpness=sharpness,
                has_camera_data=has_camera_data,
                blur_limit=blur_limit,
            )
            if reason != current:
                changes.append({"item_id": item_id, "reason": reason})
        if changes:
            session.connection().execute(
                update(InventoryItem)
                .where(InventoryItem.id == bindparam("item_id"))
                .values(cleanup_reason=bindparam("reason")),
                changes,
            )
        session.commit()
    return len(changes)
