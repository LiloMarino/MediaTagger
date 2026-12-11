"""Tabela da classificação em lote: a resposta do modelo para cada foto do inventário."""

from datetime import datetime
from typing import Literal

from sqlalchemy import JSON, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from ..state import Base, UtcDateTime

# `suggestion`: o modelo escolheu tags; `none_of_these`: nenhuma da lista serve; `failure`: a
# resposta não valeu ou a foto não abriu.
ResultStatus = Literal["suggestion", "none_of_these", "failure"]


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
