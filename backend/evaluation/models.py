"""Tabelas da avaliação: a rodada, os grupos sorteados e as mídias de cada grupo."""

from datetime import datetime
from typing import Literal

from sqlalchemy import JSON, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from ..state import Base, UtcDateTime

# `approved` é o grupo da metade que a simulação de aprovações dá como já revisada: ele não vai ao
# modelo, e as tags verdadeiras dele são referência para a outra metade.
GroupStatus = Literal["pending", "done", "failed", "approved"]


class EvalRun(Base):
    """Uma rodada guarda tudo o que a explica e a retoma: o modelo, a lista de tags, os ramos, o
    sorteio e os parâmetros da chamada."""

    __tablename__ = "eval_run"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    base_url: Mapped[str]
    model: Mapped[str]
    max_side: Mapped[int]
    # A lista de tags e os ramos da tag nova ficam congelados na rodada: a retomada usa os mesmos,
    # mesmo que a árvore do digiKam mude.
    tag_paths: Mapped[list[str]] = mapped_column(JSON)
    branches: Mapped[list[str]] = mapped_column(JSON)
    # Quantos grupos foram pedidos no sorteio.
    requested_size: Mapped[int]
    seed: Mapped[int]
    # Os parâmetros da chamada desta rodada: o tamanho do mosaico e se o pedido leva o calendário.
    mosaic_size: Mapped[int]
    use_calendar: Mapped[bool]
    # O ramo de eventos de onde saiu o calendário; nulo quando nenhum valeu.
    events_branch: Mapped[str | None]
    # O modelo de embedding de texto que mediu a qualidade do nome novo; nulo quando o servidor não
    # oferecia nenhum.
    embedding_model: Mapped[str | None]
    # Se a rodada usou as fotos parecidas, quantas fotos o índice tinha quando ela começou e, quando
    # o sinal faltou, por quê.
    similar_photos: Mapped[bool]
    index_photos: Mapped[int | None]
    similar_note: Mapped[str | None]
    # A rodada simulou a Revisão: a primeira metade dos grupos, em ordem de tempo, ficou como
    # aprovada, e a outra metade foi medida duas vezes, sem e com essa aprovação.
    simulate_approvals: Mapped[bool] = mapped_column(default=False)


class EvalGroup(Base):
    """Um grupo da Biblioteca sorteado e a resposta do modelo, dada sem ver as tags dele."""

    __tablename__ = "eval_group"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("eval_run.id", ondelete="CASCADE"), index=True)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime)
    # O calendário do grupo, sem o ano dele: uma lista de `{tag, media, years}`.
    calendar: Mapped[list[dict[str, object]]] = mapped_column(JSON)
    status: Mapped[str]
    # Na simulação de aprovações, cada grupo medido existe duas vezes: o normal roda com a metade
    # aprovada no índice e no calendário, e o `baseline` roda sem nenhuma foto da amostra.
    baseline: Mapped[bool] = mapped_column(default=False)
    # A tag da lista que o modelo deu ao grupo; nula em "novo" e em "nenhuma destas".
    group_tag: Mapped[str | None]
    # A tag nova que o modelo propôs: `{branch, name}`.
    new_tag: Mapped[dict[str, str] | None] = mapped_column(JSON)
    # A tag que o modelo daria sem lista nenhuma, com o caminho real quando a árvore a tem.
    ideal_tag: Mapped[str | None]
    description: Mapped[str | None]
    # O protocolo da resposta, como no grupo da classificação, com o motivo de atenção e os
    # candidatos que foram no pedido.
    kind: Mapped[str | None]
    missing: Mapped[str | None]
    guesses: Mapped[list[str] | None] = mapped_column(JSON)
    alternatives: Mapped[list[str] | None] = mapped_column(JSON)
    confidence: Mapped[str | None]
    attention: Mapped[str | None]
    candidates: Mapped[list[dict[str, object]] | None] = mapped_column(JSON)
    # A tag escondida da lista deste grupo (evento inédito simulado); nula nos grupos com a lista
    # inteira.
    hidden_tag: Mapped[str | None]
    # O cosseno entre o nome da tag nova e o nome da tag escondida, de -1 a 1; nulo quando não foi
    # medido.
    name_similarity: Mapped[float | None]
    # O mesmo cosseno para o nome da tag ideal, medido nos grupos de evento inédito.
    ideal_similarity: Mapped[float | None]
    calls: Mapped[int | None]
    seconds: Mapped[float | None]
    failure_reason: Mapped[str | None]
    raw_text: Mapped[str | None]


class EvalItem(Base):
    """Uma mídia do grupo; a ordem das linhas é a ordem no mosaico."""

    __tablename__ = "eval_item"

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(
        ForeignKey("eval_group.id", ondelete="CASCADE"), index=True
    )
    # A imagem no banco do digiKam e o caminho no disco, como estavam no snapshot da rodada.
    digikam_image_id: Mapped[int]
    path: Mapped[str]
    # As tags sugeríveis da foto no digiKam: a resposta certa, que o modelo nunca vê.
    true_tags: Mapped[list[str]] = mapped_column(JSON)
    # A tag do que a foto mostra, quando o modelo a viu destoar do grupo.
    content_tag: Mapped[str | None]


class DiscoveryRun(Base):
    """Uma medição da descoberta de categorias: as linhas do CSV com o grupo à mão, congeladas
    para a medição se explicar sozinha, e os modelos de embedding medidos."""

    __tablename__ = "discovery_run"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    # O CSV preenchido de onde vieram as linhas, como a pessoa o escolheu.
    csv_path: Mapped[str]
    base_url: Mapped[str]
    models: Mapped[list[str]] = mapped_column(JSON)
    # As linhas com o grupo à mão: uma lista de `{group_id, description, ideal_tag, manual_group}`.
    rows: Mapped[list[dict[str, str]]] = mapped_column(JSON)


class DiscoveryResult(Base):
    """O resultado de um modelo, um texto e um corte; quando o servidor falhou naquele modelo e
    texto, uma linha só, sem corte, com o motivo."""

    __tablename__ = "discovery_result"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("discovery_run.id", ondelete="CASCADE"), index=True
    )
    model: Mapped[str]
    # `description`, `ideal_tag` ou `both` (as duas juntas).
    text: Mapped[str]
    cutoff: Mapped[float | None]
    # As linhas que tinham esse texto e os grupos à mão entre elas.
    rows: Mapped[int]
    manual_groups: Mapped[int]
    # Os grupos que o agrupamento formou e os grupos à mão que saíram com as mesmas linhas.
    groups: Mapped[int]
    exact: Mapped[int]
    # Os pares de linhas no mesmo grupo: os que o agrupamento formou, os que estão à mão e os que
    # estão nos dois.
    predicted_pairs: Mapped[int]
    manual_pairs: Mapped[int]
    pair_hits: Mapped[int]
    error: Mapped[str | None]
