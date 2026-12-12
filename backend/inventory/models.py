"""Tabela do inventário: uma linha por arquivo encontrado numa pasta de origem."""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from ..state import Base, UtcDateTime


class InventoryItem(Base):
    __tablename__ = "inventory_item"

    id: Mapped[int] = mapped_column(primary_key=True)
    # O caminho completo, como o percurso o produziu: pastas de origem diferentes não se cruzam.
    path: Mapped[str] = mapped_column(unique=True)
    size: Mapped[int] = mapped_column(BigInteger)
    # Tamanho e mtime juntos dizem se o arquivo mudou desde o registro.
    mtime_ns: Mapped[int] = mapped_column(BigInteger)
    kind: Mapped[str]
    # Só mídia (foto e vídeo) tem hash, data e miniatura. `sha256` é o do ARQUIVO: a mudança entre
    # discos confere a cópia por ele.
    sha256: Mapped[str | None]
    # O hash do CONTEÚDO (pixels da foto, pacotes do vídeo): igual entre arquivos de bytes
    # diferentes.
    content_hash: Mapped[str | None]
    # O pHash da foto em 16 caracteres hex, e o tamanho decodificado já na orientação do EXIF.
    phash: Mapped[str | None]
    width: Mapped[int | None]
    height: Mapped[int | None]
    # O horário como a câmera o gravou, sem fuso; na data pelo mtime, o horário local.
    taken_at: Mapped[datetime | None] = mapped_column(DateTime)
    date_source: Mapped[str | None]
    # A miniatura é o arquivo `thumbnails/<id>.webp` do diretório de estado.
    has_thumbnail: Mapped[bool]
    # O motivo de a mídia não ter sido lida por inteiro (foto que não abre, arquivo ilegível).
    failure_reason: Mapped[str | None]
    # O arquivo sumiu da pasta; a linha fica.
    missing: Mapped[bool]


class LibraryHash(Base):
    """O cache das impressões digitais da Biblioteca: o caminho vale, o id do digiKam só vale
    dentro daquele banco."""

    __tablename__ = "library_hash"

    id: Mapped[int] = mapped_column(primary_key=True)
    path: Mapped[str] = mapped_column(unique=True)
    # Tamanho e mtime juntos dizem se o arquivo mudou desde o cálculo.
    size: Mapped[int] = mapped_column(BigInteger)
    mtime_ns: Mapped[int] = mapped_column(BigInteger)
    kind: Mapped[str]
    content_hash: Mapped[str | None]
    phash: Mapped[str | None]
    width: Mapped[int | None]
    height: Mapped[int | None]
    # O arquivo que não abriu fica no cache com o motivo e fora de toda comparação.
    failure_reason: Mapped[str | None]


class DuplicateMark(Base):
    """Uma mídia da entrada marcada como duplicata de um original; recalculada do zero a cada
    rodada completa."""

    __tablename__ = "duplicate_mark"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("inventory_item.id"), unique=True)
    # O caminho absoluto do original e onde ele está: `library` ou `inbox`.
    original_path: Mapped[str]
    original_location: Mapped[str]
    # `exact` (mesmo conteúdo) ou `perceptual` (a mesma imagem recomprimida ou redimensionada).
    kind: Mapped[str]
    # A distância de Hamming entre os pHashes; 0 na exata.
    distance: Mapped[int]


class DuplicateRound(Base):
    """A última rodada completa de marcação: uma única linha."""

    __tablename__ = "duplicate_round"

    id: Mapped[int] = mapped_column(primary_key=True)
    # A rodada comparou a entrada com a Biblioteca (o banco do digiKam estava configurado).
    library_compared: Mapped[bool]
    finished_at: Mapped[datetime] = mapped_column(UtcDateTime)


class KeptDuplicate(Base):
    """Uma duplicata que a pessoa desmarcou na prévia de mover duplicatas: vira mídia comum
    enquanto o hash de conteúdo for o de quando ela decidiu."""

    __tablename__ = "kept_duplicate"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("inventory_item.id"), unique=True)
    content_hash: Mapped[str]
