"""Tabelas da avaliação: a rodada e os itens sorteados."""

from datetime import datetime
from typing import Literal

from sqlalchemy import JSON, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from ..state import Base, UtcDateTime

ItemGroup = Literal["main", "people_only"]
ItemStatus = Literal["pending", "done", "failed", "missing"]


class EvalRun(Base):
    """Uma rodada guarda tudo o que a explica e a retoma: o modelo, o prompt, a lista de tags e o
    sorteio."""

    __tablename__ = "eval_run"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    base_url: Mapped[str]
    model: Mapped[str]
    prompt: Mapped[str]
    max_side: Mapped[int]
    # A lista de tags do enum fica congelada na rodada: a retomada usa a mesma, mesmo que a árvore
    # do digiKam mude.
    tag_paths: Mapped[list[str]] = mapped_column(JSON)
    requested_size: Mapped[int]
    seed: Mapped[int]


class EvalItem(Base):
    __tablename__ = "eval_item"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("eval_run.id", ondelete="CASCADE"), index=True)
    # A imagem no banco do digiKam e o caminho no disco, como estavam no snapshot da rodada.
    digikam_image_id: Mapped[int]
    path: Mapped[str]
    item_group: Mapped[str]
    # As tags sugeríveis da foto no digiKam: a resposta certa, que o modelo nunca vê.
    true_tags: Mapped[list[str]] = mapped_column(JSON)
    status: Mapped[str]
    suggested_tags: Mapped[list[str] | None] = mapped_column(JSON)
    description: Mapped[str | None]
    seconds: Mapped[float | None]
    failure_reason: Mapped[str | None]
    raw_text: Mapped[str | None]
