"""Tabela do inventário: uma linha por arquivo encontrado numa pasta de origem."""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime
from sqlalchemy.orm import Mapped, mapped_column

from ..state import Base


class InventoryItem(Base):
    __tablename__ = "inventory_item"

    id: Mapped[int] = mapped_column(primary_key=True)
    # O caminho completo, como o percurso o produziu: pastas de origem diferentes não se cruzam.
    path: Mapped[str] = mapped_column(unique=True)
    size: Mapped[int] = mapped_column(BigInteger)
    # Tamanho e mtime juntos dizem se o arquivo mudou desde o registro.
    mtime_ns: Mapped[int] = mapped_column(BigInteger)
    kind: Mapped[str]
    # Só mídia (foto e vídeo) tem hash, data e miniatura.
    sha256: Mapped[str | None]
    # O horário como a câmera o gravou, sem fuso; na data pelo mtime, o horário local.
    taken_at: Mapped[datetime | None] = mapped_column(DateTime)
    date_source: Mapped[str | None]
    # A miniatura é o arquivo `thumbnails/<id>.webp` do diretório de estado.
    has_thumbnail: Mapped[bool]
    # O motivo de a mídia não ter sido lida por inteiro (foto que não abre, arquivo ilegível).
    failure_reason: Mapped[str | None]
    # O arquivo sumiu da pasta; a linha fica.
    missing: Mapped[bool]
