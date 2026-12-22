"""Tabelas do inventário do HD, separadas do inventário da entrada: nada daqui entra na Limpeza,
na Classificação, na Revisão nem nas duplicatas da entrada."""

from datetime import datetime

from sqlalchemy import BigInteger
from sqlalchemy.orm import Mapped, mapped_column

from ..state import Base, UtcDateTime


class HdFile(Base):
    """Um arquivo encontrado na pasta do HD."""

    __tablename__ = "hd_file"

    id: Mapped[int] = mapped_column(primary_key=True)
    # O caminho completo, como o percurso o produziu.
    path: Mapped[str] = mapped_column(unique=True)
    size: Mapped[int] = mapped_column(BigInteger)
    # Tamanho e mtime juntos dizem se o arquivo mudou desde o registro.
    mtime_ns: Mapped[int] = mapped_column(BigInteger)
    # `photo`, `video`, `document` ou `other`.
    category: Mapped[str]
    # A extensão em minúsculas, sem o ponto; vazia no arquivo sem extensão.
    extension: Mapped[str]
    # Só foto e vídeo: o hash do CONTEÚDO, a mesma definição da Biblioteca, e o pHash da foto,
    # guardado sem ser comparado.
    content_hash: Mapped[str | None]
    phash: Mapped[str | None]
    # O motivo de a mídia não ter aberto.
    failure_reason: Mapped[str | None]


class HdWalkFailure(Base):
    """O que o percurso não conseguiu abrir: uma pasta que não lista, ou um item cujo `stat`
    falhou. Refeito a cada percurso."""

    __tablename__ = "hd_walk_failure"

    id: Mapped[int] = mapped_column(primary_key=True)
    path: Mapped[str] = mapped_column(unique=True)
    is_folder: Mapped[bool]
    reason: Mapped[str]


class HdRound(Base):
    """O último inventário do HD completo: uma única linha."""

    __tablename__ = "hd_round"

    id: Mapped[int] = mapped_column(primary_key=True)
    # A pasta percorrida, como estava na configuração.
    source: Mapped[str]
    # A rodada sincronizou os hashes da Biblioteca (o banco do digiKam estava configurado).
    library_compared: Mapped[bool]
    finished_at: Mapped[datetime] = mapped_column(UtcDateTime)
