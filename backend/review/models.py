"""Tabelas do rascunho da revisão: o que foi decidido para cada foto e para cada evento."""

from typing import Literal

from sqlalchemy import JSON, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from ..state import Base

# O estado gravado de uma foto. A foto sem linha (ou com linha vencida) está "a revisar".
# `edited`: as tags foram trocadas e ainda falta aprovar; `approved`: as tags são as finais;
# `rejected`: a foto sai do fluxo.
PhotoReviewState = Literal["edited", "approved", "rejected"]

# `approved`: o evento leva a tag `tag_path`; `no_event`: as fotos ficam sem a tag do evento.
EventReviewState = Literal["approved", "no_event"]


class PhotoReview(Base):
    """A decisão sobre uma foto, com a marca da resposta do modelo que foi revista. Quando o
    conteúdo, o status ou as tags sugeridas da resposta de agora diferem da marca, a linha vale
    como se não existisse."""

    __tablename__ = "photo_review"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("inventory_item.id"), unique=True)
    state: Mapped[str]
    # As tags da foto nesta decisão; vazia quando a pessoa aprovou sem tag.
    tags: Mapped[list[str]] = mapped_column(JSON)
    # A marca: o hash de conteúdo, o status e as tags sugeridas da resposta que foi revista.
    content_hash: Mapped[str]
    answer_status: Mapped[str]
    answer_tags: Mapped[list[str]] = mapped_column(JSON)


class EventReview(Base):
    """A decisão sobre um evento, ligada à assinatura dele e à marca da resposta do modelo."""

    __tablename__ = "event_review"

    id: Mapped[int] = mapped_column(primary_key=True)
    signature: Mapped[str] = mapped_column(unique=True)
    state: Mapped[str]
    # O caminho completo da tag do evento: `<ramo>/<tipo>`; nulo em `no_event`.
    tag_path: Mapped[str | None]
    # A tag ainda não existe na árvore do digiKam: ela nasce pelo sidecar.
    is_new: Mapped[bool]
    # A marca: o status e o tipo da resposta do modelo que foi revista.
    answer_status: Mapped[str | None]
    answer_event_type: Mapped[str | None]
    answer_suggested_name: Mapped[str | None]
