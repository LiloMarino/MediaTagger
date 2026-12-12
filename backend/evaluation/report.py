"""Relatório de uma rodada: sai das linhas dos grupos e das mídias, então uma rodada parada tem
relatório."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel

from .models import EvalGroup, EvalItem

SECONDS_PER_HOUR = 3600


@dataclass(frozen=True)
class GroupRows:
    """Um grupo da rodada e as mídias dele, na ordem do mosaico."""

    group: EvalGroup
    items: Sequence[EvalItem]


class Rate(BaseModel):
    """Acertos de um total de mídias: o percentual só se lê junto com o tamanho da amostra."""

    hits: int
    total: int


class TagStat(BaseModel):
    tag: str
    # Mídias com resposta que têm a tag na Biblioteca.
    with_tag: int
    # Mídias a que o app daria a tag.
    given: int
    # Mídias que têm a tag e a receberiam.
    hits: int


class GroupOutcomes(BaseModel):
    """Como o modelo respondeu os grupos que ele respondeu."""

    total: int
    tag: int
    new_tag: int
    none_of_these: int


class FailureReason(BaseModel):
    reason: str
    count: int


class Failures(BaseModel):
    # Grupos processados (com resposta válida ou falha) e quantos falharam.
    processed: int
    failed: int
    reasons: list[FailureReason]


class Timing(BaseModel):
    # Grupos com resposta, as mídias deles e o tempo médio por mídia.
    answered_groups: int
    media: int
    seconds_per_media: float | None
    # As fotos da pasta de entrada de agora e o tempo que levariam no ritmo médio.
    inbox_photos: int | None
    projected_hours: float | None


class Report(BaseModel):
    # A tag que a mídia receberia (a de conteúdo, se destoa; senão a do grupo) está entre as tags
    # dela na Biblioteca.
    accuracy: Rate
    # O teto sobre os mesmos grupos: o acerto se todo grupo recebesse a tag mais comum entre as
    # mídias dele.
    ceiling: Rate
    groups: GroupOutcomes
    # As chamadas ao modelo gastas nos grupos processados.
    calls: int
    tags: list[TagStat]
    failures: Failures
    timing: Timing
    # Grupos que ainda esperam resposta.
    pending: int


def received_tag(group: EvalGroup, item: EvalItem) -> str | None:
    """A tag que a mídia receberia: a de conteúdo, se ela destoa do grupo; senão a do grupo."""
    return item.content_tag or group.group_tag


def _ceiling_hits(items: Sequence[EvalItem]) -> int:
    """As mídias que acertam se o grupo recebesse a tag mais comum entre elas."""
    counts = Counter(tag for item in items for tag in set(item.true_tags))
    return max(counts.values(), default=0)


def compute_report(rows: Sequence[GroupRows], *, inbox_photos: int | None = None) -> Report:
    """As falhas e os grupos pendentes ficam fora das contas de acerto e de teto."""
    done = [row for row in rows if row.group.status == "done"]
    failed = [row for row in rows if row.group.status == "failed"]

    hits = 0
    media = 0
    ceiling = 0
    with_tag: Counter[str] = Counter()
    given: Counter[str] = Counter()
    tag_hits: Counter[str] = Counter()
    for row in done:
        ceiling += _ceiling_hits(row.items)
        for item in row.items:
            media += 1
            tag = received_tag(row.group, item)
            true = set(item.true_tags)
            with_tag.update(true)
            if tag is not None:
                given[tag] += 1
                if tag in true:
                    hits += 1
                    tag_hits[tag] += 1

    outcomes = GroupOutcomes(
        total=len(done),
        tag=sum(1 for row in done if row.group.group_tag is not None),
        new_tag=sum(1 for row in done if row.group.new_tag is not None),
        none_of_these=sum(
            1 for row in done if row.group.group_tag is None and row.group.new_tag is None
        ),
    )
    reasons = Counter(row.group.failure_reason or "sem motivo" for row in failed)
    failures = Failures(
        processed=len(done) + len(failed),
        failed=len(failed),
        reasons=[
            FailureReason(reason=reason, count=count)
            for reason, count in sorted(reasons.items(), key=lambda pair: (-pair[1], pair[0]))
        ],
    )

    # Só o servidor que respondeu entra no tempo; a falha antes dele não conta.
    timed = [
        row
        for row in rows
        if row.group.seconds is not None
        and (row.group.status == "done" or row.group.raw_text is not None)
    ]
    timed_media = sum(len(row.items) for row in timed)
    total_seconds = sum(row.group.seconds or 0.0 for row in timed)
    per_media = total_seconds / timed_media if timed_media else None
    timing = Timing(
        answered_groups=len(timed),
        media=timed_media,
        seconds_per_media=per_media,
        inbox_photos=inbox_photos,
        projected_hours=(
            None
            if per_media is None or inbox_photos is None
            else inbox_photos * per_media / SECONDS_PER_HOUR
        ),
    )

    return Report(
        accuracy=Rate(hits=hits, total=media),
        ceiling=Rate(hits=ceiling, total=media),
        groups=outcomes,
        calls=sum(row.group.calls or 0 for row in rows),
        tags=[
            TagStat(tag=tag, with_tag=with_tag[tag], given=given[tag], hits=tag_hits[tag])
            for tag in sorted({*with_tag, *given})
        ],
        failures=failures,
        timing=timing,
        pending=sum(1 for row in rows if row.group.status == "pending"),
    )
