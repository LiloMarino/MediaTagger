"""Tabelas do modo sem o digiKam: o catálogo da Biblioteca lido dos sidecars e a lista de tags que
o app cuida."""

from datetime import datetime

from sqlalchemy import JSON, BigInteger, DateTime
from sqlalchemy.orm import Mapped, mapped_column

from ..state import Base


class FolderMedia(Base):
    """Uma foto ou um vídeo da Biblioteca, com as tags do sidecar e a data, guardados para a
    próxima leitura não abrir de novo o que não mudou. O `id` é a identidade estável da mídia no
    catálogo enquanto o caminho existir."""

    __tablename__ = "folder_media"

    id: Mapped[int] = mapped_column(primary_key=True)
    path: Mapped[str] = mapped_column(unique=True)
    size: Mapped[int] = mapped_column(BigInteger)
    mtime_ns: Mapped[int] = mapped_column(BigInteger)
    # `photo` ou `video`.
    kind: Mapped[str]
    # O tamanho e o mtime do sidecar `nome.ext.xmp` lido; nulos quando a mídia não tem sidecar.
    sidecar_size: Mapped[int | None] = mapped_column(BigInteger)
    sidecar_mtime_ns: Mapped[int | None] = mapped_column(BigInteger)
    # Os caminhos de tag do sidecar (`Evento/Natal`), como estão gravados nele.
    tags: Mapped[list[str]] = mapped_column(JSON)
    # A data da mídia, sem fuso: o EXIF da foto, depois o nome do arquivo, depois o mtime.
    taken_at: Mapped[datetime | None] = mapped_column(DateTime)


class AppTag(Base):
    """Uma tag da lista que o app cuida no modo sem o digiKam. A lista guarda cada caminho e os
    ancestrais dele (`Evento` e `Evento/Natal`)."""

    __tablename__ = "app_tag"

    id: Mapped[int] = mapped_column(primary_key=True)
    path: Mapped[str] = mapped_column(unique=True)
