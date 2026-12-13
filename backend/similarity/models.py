"""Tabela do índice de fotos parecidas: o vetor de cada foto da Biblioteca com tag sugerível."""

from datetime import datetime

from sqlalchemy import JSON, BigInteger, DateTime, LargeBinary
from sqlalchemy.orm import Mapped, mapped_column

from ..state import Base


class PhotoVector(Base):
    """O vetor de uma foto da Biblioteca. O caminho, o tamanho e o mtime dizem se o arquivo é o
    mesmo da última vez; o nome do modelo, de que embedding o vetor saiu."""

    __tablename__ = "photo_vector"

    id: Mapped[int] = mapped_column(primary_key=True)
    path: Mapped[str] = mapped_column(unique=True)
    size: Mapped[int] = mapped_column(BigInteger)
    mtime_ns: Mapped[int] = mapped_column(BigInteger)
    model: Mapped[str]
    # O vetor normalizado, em float32.
    vector: Mapped[bytes] = mapped_column(LargeBinary)
    # As tags sugeríveis da foto no digiKam, como estavam na última atualização do índice.
    tags: Mapped[list[str]] = mapped_column(JSON)
    # A data da foto no digiKam: o voto deixa de fora as fotos perto do grupo medido.
    taken_at: Mapped[datetime | None] = mapped_column(DateTime)
