"""Tabela da classificação em lote: a resposta do modelo para cada foto do inventário."""

from datetime import datetime
from typing import Literal

from sqlalchemy import JSON, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from ..state import Base, UtcDateTime

# `suggestion`: o modelo escolheu tags; `none_of_these`: nenhuma da lista serve; `failure`: a
# resposta não valeu ou a foto não abriu.
ResultStatus = Literal["suggestion", "none_of_these", "failure"]

# `suggestion`: o modelo escolheu um tipo da lista ou propôs um novo; `failure`: a resposta não
# valeu ou o evento não tinha miniatura. Sem pergunta feita, o status é nulo.
EventStatus = Literal["suggestion", "failure"]


class ClassificationResult(Base):
    """A resposta guardada de uma foto. Ela vale enquanto o hash de conteúdo do item for o de
    quando foi classificada; se o conteúdo muda, a foto volta à fila e a linha é refeita."""

    __tablename__ = "classification_result"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("inventory_item.id"), unique=True)
    content_hash: Mapped[str]
    status: Mapped[str]
    # Caminhos exatos da árvore do digiKam; vazio em `none_of_these` e em `failure`.
    suggested_tags: Mapped[list[str]] = mapped_column(JSON)
    description: Mapped[str | None]
    failure_reason: Mapped[str | None]
    # O que o servidor devolveu, quando houve resposta.
    raw_text: Mapped[str | None]
    model: Mapped[str]
    classified_at: Mapped[datetime] = mapped_column(UtcDateTime)


class Event(Base):
    """Um grupo de fotos seguidas no tempo e a resposta do modelo sobre o tipo dele. A assinatura
    identifica os membros e o conteúdo de cada um: com a mesma assinatura, a resposta vale."""

    __tablename__ = "event"

    id: Mapped[int] = mapped_column(primary_key=True)
    signature: Mapped[str] = mapped_column(unique=True)
    # A data da primeira e da última foto, como o `taken_at` dos itens: hora da câmera, sem fuso.
    starts_at: Mapped[datetime] = mapped_column(DateTime)
    ends_at: Mapped[datetime] = mapped_column(DateTime)
    photo_count: Mapped[int]
    status: Mapped[str | None]
    # O nome de um filho do ramo de eventos; nulo no tipo novo e sem resposta.
    event_type: Mapped[str | None]
    is_new: Mapped[bool]
    # O nome que o modelo sugere para o tipo novo.
    suggested_name: Mapped[str | None]
    failure_reason: Mapped[str | None]
    # O que o servidor devolveu, quando houve resposta.
    raw_text: Mapped[str | None]
    model: Mapped[str | None]
    # Nulo enquanto o modelo não foi perguntado.
    answered_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class EventMember(Base):
    """A foto de um evento; cada foto está em um evento só."""

    __tablename__ = "event_member"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("event.id"))
    item_id: Mapped[int] = mapped_column(ForeignKey("inventory_item.id"), unique=True)
