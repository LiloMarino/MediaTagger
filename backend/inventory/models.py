"""Tabela do inventário: uma linha por arquivo encontrado numa pasta de origem."""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Float, ForeignKey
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
    # Só mídia (foto e vídeo) tem hash, data e miniatura (a do vídeo é o quadro do meio). `sha256`
    # é o do ARQUIVO: a mudança entre discos confere a cópia por ele.
    sha256: Mapped[str | None]
    # O hash do CONTEÚDO (pixels da foto, pacotes do vídeo): igual entre arquivos de bytes
    # diferentes.
    content_hash: Mapped[str | None]
    # O pHash da foto em 16 caracteres hex, e o tamanho decodificado já na orientação do EXIF.
    phash: Mapped[str | None]
    width: Mapped[int | None]
    height: Mapped[int | None]
    # A duração do vídeo em segundos; vazia na foto e no vídeo cuja duração o ffmpeg não informou.
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    # O horário como a câmera o gravou, sem fuso; na data pelo mtime ou pelo `creation_time` do
    # vídeo (UTC no arquivo), o horário local.
    taken_at: Mapped[datetime | None] = mapped_column(DateTime)
    date_source: Mapped[str | None]
    # A miniatura é o arquivo `thumbnails/<id>.webp` do diretório de estado.
    has_thumbnail: Mapped[bool]
    # Os sinais da Limpeza, calculados uma vez por foto: a variância do laplaciano da miniatura em
    # tons de cinza (quanto menor, mais borrada) e se o EXIF traz a marca ou o modelo da câmera.
    # Vazios até o cálculo; `has_camera_data` vazio também quando o EXIF não pôde ser lido.
    sharpness: Mapped[float | None] = mapped_column(Float)
    has_camera_data: Mapped[bool | None]
    # O motivo da pré-marcação de descarte (`print` ou `blurry`), refeito a partir dos sinais, do
    # nome e do limite de nitidez; vazio quando a foto não é sugerida para sair.
    cleanup_reason: Mapped[str | None]
    # A decisão de quem usa na Limpeza: `discard`, `keep` ou vazio (vale a pré-marcação).
    cleanup_decision: Mapped[str | None]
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


class DuplicateGroup(Base):
    """Um grupo de duplicatas: mídias ligadas por conteúdo igual ou por pHash dentro da tolerância.
    Recalculado do zero a cada busca; a escolha de referência de quem usa vive à parte, em
    `DuplicateReference`."""

    __tablename__ = "duplicate_group"

    id: Mapped[int] = mapped_column(primary_key=True)
    # O SHA-256 dos caminhos dos membros em ordem: o mesmo grupo (as mesmas cópias) tem a mesma
    # chave a cada busca.
    key: Mapped[str] = mapped_column(unique=True)


class DuplicateMember(Base):
    """Uma mídia de um grupo. `reference` é a que fica; `copy` é a cópia da entrada que pode sair
    (marcada ou não na tela: a marca não vai ao banco); `protected` é a que o app nunca tira por
    aqui (a da Biblioteca e a cópia que a pessoa decidiu manter)."""

    __tablename__ = "duplicate_member"

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("duplicate_group.id"), index=True)
    # O item da entrada; vazio na mídia da Biblioteca.
    item_id: Mapped[int | None] = mapped_column(ForeignKey("inventory_item.id"), unique=True)
    # O caminho absoluto e onde a mídia está: `library` ou `inbox`.
    path: Mapped[str]
    location: Mapped[str]
    role: Mapped[str]
    # Em relação à referência: `exact` (mesmo conteúdo) ou `perceptual` (a mesma imagem
    # recomprimida ou redimensionada); a própria referência é `exact`.
    kind: Mapped[str]
    # A distância de Hamming entre o pHash do membro e o da referência; 0 na exata.
    distance: Mapped[int]


class DuplicateReference(Base):
    """A referência que a pessoa escolheu para um grupo, válida enquanto o grupo tiver as mesmas
    cópias (a mesma chave)."""

    __tablename__ = "duplicate_reference"

    id: Mapped[int] = mapped_column(primary_key=True)
    group_key: Mapped[str] = mapped_column(unique=True)
    path: Mapped[str]


class DuplicateRound(Base):
    """A última busca de duplicatas completa: uma única linha."""

    __tablename__ = "duplicate_round"

    id: Mapped[int] = mapped_column(primary_key=True)
    # A rodada comparou a entrada com a Biblioteca (o banco do digiKam estava configurado).
    library_compared: Mapped[bool]
    finished_at: Mapped[datetime] = mapped_column(UtcDateTime)
    # A faixa de semelhança com que a busca rodou (o `phash_limit` e o `max_similarity` da
    # configuração no início dela); vazia na rodada gravada antes de a faixa ser guardada.
    phash_limit: Mapped[int | None]
    max_similarity: Mapped[int | None]


class CleanupRound(Base):
    """A última pré-marcação automática da Limpeza: uma linha, com os limites com que rodou."""

    __tablename__ = "cleanup_round"

    id: Mapped[int] = mapped_column(primary_key=True)
    blur_limit: Mapped[float] = mapped_column(Float)
    min_side: Mapped[int]


class KeptDuplicate(Base):
    """Uma cópia que a pessoa decidiu manter ("Manter as duas"): vira mídia comum enquanto o hash de
    conteúdo for o de quando ela decidiu, e "Voltar a ser duplicata" apaga o registro."""

    __tablename__ = "kept_duplicate"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("inventory_item.id"), unique=True)
    content_hash: Mapped[str]
