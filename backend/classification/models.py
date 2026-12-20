"""Tabelas da classificação em lote: os grupos pelo tempo e a resposta do modelo para cada um."""

from datetime import datetime
from typing import Literal

from sqlalchemy import JSON, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from ..state import Base, UtcDateTime

# O que o modelo respondeu para o grupo: `tag` (uma tag da lista), `new` (uma tag nova num ramo,
# ainda sem nome definitivo), `none_of_these` (nenhuma serve) ou `failure` (a resposta não valeu ou
# nenhuma imagem do grupo abriu). Sem pergunta feita, o desfecho é nulo.
GroupOutcome = Literal["tag", "new", "none_of_these", "failure"]

# Quem respondeu o grupo (D14): 0 são as fotos parecidas, sem o modelo de visão; 1 é o modelo de
# visão; 2 é o modelo maior, que responde de novo o grupo que o de visão não resolveu. Nulo enquanto
# o grupo não foi respondido.
ClassificationLevel = Literal[0, 1, 2]

SIMILAR_LEVEL: ClassificationLevel = 0
MODEL_LEVEL: ClassificationLevel = 1
HEAVY_LEVEL: ClassificationLevel = 2


class ClassificationGroup(Base):
    """Um grupo de mídias seguidas no tempo e a resposta do modelo sobre ele. A assinatura
    identifica os membros e o conteúdo de cada um: com a mesma assinatura, a resposta vale."""

    __tablename__ = "classification_group"

    id: Mapped[int] = mapped_column(primary_key=True)
    signature: Mapped[str] = mapped_column(unique=True)
    # A data da primeira e da última mídia, como o `taken_at` dos itens: hora da câmera, sem fuso.
    # Nulas na mídia sem data, que forma um grupo de uma.
    starts_at: Mapped[datetime | None] = mapped_column(DateTime)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime)
    media_count: Mapped[int]
    outcome: Mapped[str | None]
    # O caminho exato da tag, quando o desfecho é `tag`.
    tag: Mapped[str | None]
    # O ramo (caminho da tag) e o nome que o modelo propõe, quando o desfecho é `new`.
    new_branch: Mapped[str | None]
    new_name: Mapped[str | None]
    # A tag que o modelo daria sem lista nenhuma, com o caminho real quando a árvore a tem; nula no
    # grupo do nível 0 e quando o modelo não deu um caminho válido.
    ideal_tag: Mapped[str | None]
    # As tags novas que as fotos parecidas acrescentaram ao grupo depois da resposta, cada uma com
    # o motivo (`AddedTag`); nula quando nenhuma entrou.
    added_tags: Mapped[list[dict[str, str]] | None] = mapped_column(JSON)
    description: Mapped[str | None]
    failure_reason: Mapped[str | None]
    # O que o servidor devolveu, quando houve resposta que não valeu.
    raw_text: Mapped[str | None]
    model: Mapped[str | None]
    # Quantas chamadas o grupo custou.
    calls: Mapped[int | None]
    # O protocolo da resposta (D13): o tipo (`existing`, `needs_complement` ou `new`), o que falta
    # num tipo que pede complemento e os palpites dele, as outras tags que serviriam e a confiança
    # (`high`, `medium` ou `low`).
    kind: Mapped[str | None]
    missing: Mapped[str | None]
    guesses: Mapped[list[str] | None] = mapped_column(JSON)
    alternatives: Mapped[list[str] | None] = mapped_column(JSON)
    confidence: Mapped[str | None]
    # Por que o grupo precisa de atenção na Revisão; nulo no grupo pronto para aprovar.
    attention: Mapped[str | None]
    # Os candidatos que foram no pedido: uma lista de `{tag, reasons, share}`.
    candidates: Mapped[list[dict[str, object]] | None] = mapped_column(JSON)
    level: Mapped[int | None]
    # Nulo enquanto o grupo não foi respondido.
    answered_at: Mapped[datetime | None] = mapped_column(UtcDateTime)


class GroupMember(Base):
    """A mídia de um grupo; cada mídia está em um grupo só."""

    __tablename__ = "classification_group_member"

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("classification_group.id"), index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("inventory_item.id"), unique=True)
    # O conteúdo da mídia quando o grupo foi montado: mudou, a linha deixa de valer.
    content_hash: Mapped[str]
    # A tag do que a mídia mostra, quando ela destoa do grupo.
    content_tag: Mapped[str | None]
    # As tags que a mídia recebe da resposta: a do grupo (quando é uma tag da lista) e a de
    # conteúdo. Vazia sem resposta e nos desfechos sem tag.
    suggested_tags: Mapped[list[str]] = mapped_column(JSON)
