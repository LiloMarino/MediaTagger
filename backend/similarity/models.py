"""Tabelas do índice de fotos parecidas: o vetor de cada foto de referência (D13) e o vetor das
mídias da entrada que a classificação já calculou."""

from datetime import datetime
from typing import Literal

from sqlalchemy import JSON, BigInteger, DateTime, ForeignKey, LargeBinary
from sqlalchemy.orm import Mapped, mapped_column

from ..state import Base

# De onde a linha do índice vem: a Biblioteca do digiKam ou uma foto da entrada aprovada na
# Revisão.
VectorOrigin = Literal["library", "review"]


class PhotoVector(Base):
    """O vetor de uma foto de referência. O caminho, o tamanho e o mtime dizem se o arquivo é o
    mesmo da última vez; o nome do modelo, de que embedding o vetor saiu."""

    __tablename__ = "photo_vector"

    id: Mapped[int] = mapped_column(primary_key=True)
    path: Mapped[str] = mapped_column(unique=True)
    size: Mapped[int] = mapped_column(BigInteger)
    mtime_ns: Mapped[int] = mapped_column(BigInteger)
    model: Mapped[str]
    # O vetor normalizado, em float32.
    vector: Mapped[bytes] = mapped_column(LargeBinary)
    # As tags da foto: as sugeríveis no digiKam (`library`) ou as aprovadas na Revisão (`review`).
    tags: Mapped[list[str]] = mapped_column(JSON)
    # A data da foto: o voto deixa de fora as fotos perto do grupo medido.
    taken_at: Mapped[datetime | None] = mapped_column(DateTime)
    origin: Mapped[str] = mapped_column(default="library")
    # O item da entrada que deu origem à linha `review`; nulo na linha da Biblioteca.
    item_id: Mapped[int | None]
    # O instante (ns) da última mudança da linha `review`: o maior valor entre as linhas, junto com
    # a contagem, muda a cada aprovação ou retirada e diz se a cópia em memória ficou velha.
    revision: Mapped[int] = mapped_column(BigInteger, default=0)


class ExcludedTag(Base):
    """Uma tag da árvore do digiKam que o modelo não sugere (pessoa, ramo interno, ramo só de
    pessoas ou que só organiza filhas). O índice não guarda esta tag nas linhas `review`; a tag que
    a árvore ainda não conhece (a criada na Revisão) não está aqui e entra."""

    __tablename__ = "excluded_tag"

    tag: Mapped[str] = mapped_column(primary_key=True)


class ItemVector(Base):
    """O vetor que a classificação calculou para uma mídia da entrada, guardado para a aprovação
    não recalcular. O tamanho e o mtime dizem se o arquivo é o mesmo de quando o vetor saiu."""

    __tablename__ = "item_vector"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("inventory_item.id"), unique=True)
    size: Mapped[int] = mapped_column(BigInteger)
    mtime_ns: Mapped[int] = mapped_column(BigInteger)
    model: Mapped[str]
    # O vetor normalizado, em float32.
    vector: Mapped[bytes] = mapped_column(LargeBinary)
