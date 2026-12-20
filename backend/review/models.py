"""Tabela do rascunho da revisão: o que foi decidido para cada foto."""

from typing import Literal

from sqlalchemy import JSON, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from ..state import Base

# O estado gravado de uma foto. A foto sem linha (ou com linha vencida) está "a revisar".
# `edited`: as tags foram trocadas e ainda falta aprovar; `approved`: as tags são as finais;
# `rejected`: a foto sai do fluxo.
PhotoReviewState = Literal["edited", "approved", "rejected"]


class PhotoReview(Base):
    """A decisão sobre uma foto, com a marca da resposta do modelo que foi revista. Quando o
    conteúdo, o desfecho do grupo ou as tags sugeridas da foto diferem da marca, a linha vale
    como se não existisse."""

    __tablename__ = "photo_review"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("inventory_item.id"), unique=True)
    state: Mapped[str]
    # As tags da foto nesta decisão; vazia quando a pessoa aprovou sem tag.
    tags: Mapped[list[str]] = mapped_column(JSON)
    # A marca: o hash de conteúdo, o desfecho do grupo e as tags sugeridas da foto que foram
    # revistos.
    content_hash: Mapped[str]
    answer_status: Mapped[str]
    answer_tags: Mapped[list[str]] = mapped_column(JSON)


class RefusedTag(Base):
    """Uma tag sugerida que a pessoa recusou, pelo caminho normalizado: ela não volta a ser
    sugerida."""

    __tablename__ = "refused_tag"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(unique=True)
