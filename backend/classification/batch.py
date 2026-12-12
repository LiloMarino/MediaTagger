"""O que as duas fases do lote (fotos e eventos) compartilham: o universo elegível, os limites e a
guarda contra o servidor do modelo com problema."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import ColumnElement

from .. import llm
from ..inventory.duplicates import marked_items
from ..inventory.models import InventoryItem
from ..jobs import JobContext

# Quantas falhas seguidas do servidor (erro HTTP ou tempo esgotado) encerram o lote.
SERVER_TROUBLE_LIMIT = 3

# O relógio local, sem fuso: o horário de parada é o que o relógio da parede mostra.
Clock = Callable[[], datetime]


def eligible_photos() -> list[ColumnElement[bool]]:
    """As fotos que o lote considera: presentes, lidas por inteiro, com hash de conteúdo e fora
    das marcas de duplicata."""
    return [
        InventoryItem.kind == "photo",
        InventoryItem.missing.is_(False),
        InventoryItem.failure_reason.is_(None),
        InventoryItem.content_hash.is_not(None),
        InventoryItem.id.not_in(marked_items()),
    ]


@dataclass(frozen=True)
class BatchLimits:
    """Os limites opcionais do lote, conferidos entre uma unidade e outra."""

    max_items: int | None
    # O instante local em que o lote para.
    stop_at: datetime | None


@dataclass(frozen=True)
class Unit:
    """A unidade que a fase pergunta ao modelo, nos termos das mensagens de parada."""

    article: str
    singular: str
    # O plural já com o adjetivo "seguidas"/"seguidos" que concorda com ele.
    plural_in_a_row: str


PHOTOS = Unit("A", "foto", "fotos seguidas")
EVENTS = Unit("O", "evento", "eventos seguidos")


class BatchGuard:
    """Os limites e o servidor do modelo, vistos entre uma unidade e outra e ao longo das duas
    fases: o máximo de mídias conta as fotos e os eventos perguntados na rodada, e a sequência de
    falhas do servidor segue de uma fase à outra."""

    def __init__(self, context: JobContext, limits: BatchLimits, clock: Clock) -> None:
        self._context = context
        self._limits = limits
        self._clock = clock
        self._asked = 0
        self._trouble_streak = 0

    def must_stop(self) -> bool:
        """Antes da próxima unidade: a parada, do pedido ou do limite, vale depois da unidade em
        curso."""
        if self._context.stop_requested:
            return True
        reason = self._limit_reason()
        if reason is None:
            return False
        self._context.stop(reason)
        return True

    def _limit_reason(self) -> str | None:
        limits = self._limits
        if limits.max_items is not None and self._asked >= limits.max_items:
            return f"Chegou no limite de {limits.max_items} mídias."
        if limits.stop_at is not None and self._clock() >= limits.stop_at:
            return f"Chegou no horário de parada, {limits.stop_at:%H:%M}."
        return None

    def server_unreachable(self, failure: llm.Failure | None, unit: Unit) -> bool:
        """O servidor não atendeu: o lote para e a unidade em curso segue na fila."""
        if failure is None or failure.error_kind != "connection":
            return False
        self._context.stop(
            f"O servidor do modelo não respondeu: {failure.reason}. "
            f"{unit.article} {unit.singular} em curso continua na fila."
        )
        return True

    def server_in_trouble(self, failure: llm.Failure | None, unit: Unit) -> bool:
        """Conta a unidade perguntada. Falhas seguidas do servidor (erro HTTP, tempo esgotado)
        contam juntas; qualquer outro desfecho zera a contagem. Chegando ao limite o lote para."""
        self._asked += 1
        if failure is None or failure.error_kind not in llm.SERVER_TROUBLE_KINDS:
            self._trouble_streak = 0
            return False
        self._trouble_streak += 1
        if self._trouble_streak < SERVER_TROUBLE_LIMIT:
            return False
        self._context.stop(
            f"O servidor do modelo parece com problema: {SERVER_TROUBLE_LIMIT} "
            f"{unit.plural_in_a_row} falharam. Último motivo: {failure.reason}."
        )
        return True
