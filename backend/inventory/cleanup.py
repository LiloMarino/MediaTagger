"""O estado da Limpeza no inventário: as mídias (foto e vídeo) que a etapa considera, quais estão
marcadas para descarte e a pré-marcação refeita a partir dos sinais guardados."""

from typing import Literal, cast

from sqlalchemy import ColumnElement, bindparam, case, delete, select, update

from ..mediafiles import MediaKind, relative_to_inbox
from ..state import StateDatabase
from .duplicates import marked_items
from .models import CleanupRound, InventoryItem
from .signals import premark_reason

DISCARD = "discard"
KEEP = "keep"

# Os quatro estados de uma mídia na Limpeza: sem decisão (nem motivo nem decisão), descartada
# automaticamente (motivo e sem decisão), descartada por quem usa e mantida.
CleanupState = Literal["none", "auto", "discarded", "kept"]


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


def cleanup_state() -> ColumnElement[str]:
    """O estado de cada mídia na Limpeza: a decisão de quem usa vale; sem decisão, o motivo da
    pré-marcação faz dela uma sugestão automática."""
    return case(
        (InventoryItem.cleanup_decision == DISCARD, "discarded"),
        (InventoryItem.cleanup_decision == KEEP, "kept"),
        (InventoryItem.cleanup_reason.is_not(None), "auto"),
        else_="none",
    )


def marked_for_cleanup() -> ColumnElement[bool]:
    """A foto vai para o descarte: a pessoa decidiu descartar, ou não decidiu e a pré-marcação a
    sugere."""
    return cleanup_state().in_(("discarded", "auto"))


def not_marked_for_cleanup() -> ColumnElement[bool]:
    """A foto segue o fluxo: a pessoa decidiu mantê-la, ou não decidiu e nada a sugere."""
    return cleanup_state().in_(("kept", "none"))


def remark(database: StateDatabase, inbox: str, blur_limit: float, min_side: int) -> int:
    """Refaz a pré-marcação de toda foto e vídeo registrados a partir dos sinais guardados, do
    caminho e dos limites de agora (nitidez e lado maior); as decisões de quem usa ficam como
    estão. Guarda os limites com que rodou: é com eles que a tela sabe se um limite mudou desde a
    última marcação. Devolve quantas mídias mudaram."""
    with database.session() as session:
        rows = session.execute(
            select(
                InventoryItem.id,
                InventoryItem.path,
                InventoryItem.kind,
                InventoryItem.width,
                InventoryItem.height,
                InventoryItem.sharpness,
                InventoryItem.has_camera_data,
                InventoryItem.cleanup_reason,
            ).where(InventoryItem.kind.in_(("photo", "video")))
        ).all()
        changes = []
        for item_id, path, kind, width, height, sharpness, has_camera_data, current in rows:
            reason = premark_reason(
                relative_to_inbox(path, inbox),
                kind=cast(MediaKind, kind),
                width=width,
                height=height,
                sharpness=sharpness,
                has_camera_data=has_camera_data,
                blur_limit=blur_limit,
                min_side=min_side,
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
        session.execute(delete(CleanupRound))
        session.add(CleanupRound(blur_limit=blur_limit, min_side=min_side))
        session.commit()
    return len(changes)
