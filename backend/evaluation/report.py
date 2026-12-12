"""Relatório de uma rodada: sai das linhas dos itens, então uma rodada parada tem relatório."""

from collections import Counter
from collections.abc import Collection, Sequence
from typing import Literal

from pydantic import BaseModel

from ..llm import NONE_OF_THESE
from .models import EvalItem

SECONDS_PER_HOUR = 3600

PhotoOutcome = Literal["wrong_tag", "none_of_these", "incomplete", "correct"]


class Groups(BaseModel):
    """Os quatro grupos do grupo principal: cada foto com resposta válida cai em exatamente um."""

    total: int
    wrong_tag: int
    none_of_these: int
    incomplete: int
    correct: int


class TagStat(BaseModel):
    tag: str
    # Fotos do grupo principal que têm a tag.
    with_tag: int
    # Vezes que o modelo disse a tag.
    said: int
    # Fotos que têm a tag e em que o modelo a disse: é o acerto das duas frases do relatório
    # ("das fotos que têm X, o modelo disse X em tantas" e "das vezes que disse X, tantas certas").
    hits: int


class InventedTag(BaseModel):
    tag: str
    count: int


class PeopleOnly(BaseModel):
    """Fotos sem tag fora de pessoa: o certo é o modelo dizer "nenhuma destas"."""

    total: int
    none_of_these: int
    invented: list[InventedTag]


class FailureReason(BaseModel):
    reason: str
    count: int


class Failures(BaseModel):
    # Fotos processadas (com resposta válida ou falha) e quantas delas falharam.
    processed: int
    failed: int
    reasons: list[FailureReason]


class Timing(BaseModel):
    # Fotos em que o servidor respondeu, e o tempo médio delas.
    answered: int
    mean_seconds: float | None
    # As fotos da pasta de entrada de agora e o tempo que levariam no ritmo médio.
    inbox_photos: int | None
    projected_hours: float | None


class Report(BaseModel):
    groups: Groups
    tags: list[TagStat]
    people_only: PeopleOnly
    failures: Failures
    timing: Timing
    # Fora de todas as contas: o arquivo sumiu do disco.
    missing: int
    pending: int


def classify_photo(true_tags: Collection[str], said: Collection[str]) -> PhotoOutcome:
    """O grupo da foto, conferido nesta ordem: a tag errada vale mais que o "nenhuma destas"
    indevido, que vale mais que a resposta incompleta."""
    real_said = {tag for tag in said if tag != NONE_OF_THESE}
    true = set(true_tags)
    if real_said - true:
        return "wrong_tag"
    if NONE_OF_THESE in said and true:
        return "none_of_these"
    if true - real_said:
        return "incomplete"
    return "correct"


def _is_answered(item: EvalItem) -> bool:
    """O servidor respondeu: uma resposta válida, ou uma resposta que não serviu."""
    if item.seconds is None:
        return False
    return item.status == "done" or (item.status == "failed" and item.raw_text is not None)


def _tag_stats(answered: Sequence[EvalItem]) -> list[TagStat]:
    true_by_item = [set(item.true_tags) for item in answered]
    said_by_item = [set(item.suggested_tags or []) - {NONE_OF_THESE} for item in answered]
    tags = sorted(set().union(*true_by_item, *said_by_item))
    stats: list[TagStat] = []
    for tag in tags:
        has = [tag in true for true in true_by_item]
        said = [tag in said_tags for said_tags in said_by_item]
        stats.append(
            TagStat(
                tag=tag,
                with_tag=sum(has),
                said=sum(said),
                hits=sum(h and s for h, s in zip(has, said, strict=True)),
            )
        )
    return stats


def compute_report(items: Sequence[EvalItem], *, inbox_photos: int | None = None) -> Report:
    """As falhas e os `missing` ficam fora dos grupos e das contas por tag; o grupo só pessoas
    tem a própria linha e também fica fora delas."""
    main = [i for i in items if i.item_group == "main" and i.status == "done"]
    people = [i for i in items if i.item_group == "people_only" and i.status == "done"]

    outcomes = Counter(classify_photo(i.true_tags, i.suggested_tags or []) for i in main)
    groups = Groups(
        total=len(main),
        wrong_tag=outcomes["wrong_tag"],
        none_of_these=outcomes["none_of_these"],
        incomplete=outcomes["incomplete"],
        correct=outcomes["correct"],
    )

    invented: Counter[str] = Counter()
    for item in people:
        invented.update(set(item.suggested_tags or []) - {NONE_OF_THESE})
    people_only = PeopleOnly(
        total=len(people),
        none_of_these=sum(NONE_OF_THESE in (i.suggested_tags or []) for i in people),
        invented=[
            InventedTag(tag=tag, count=count)
            for tag, count in sorted(invented.items(), key=lambda pair: (-pair[1], pair[0]))
        ],
    )

    failed = [i for i in items if i.status == "failed"]
    reasons = Counter(i.failure_reason or "sem motivo" for i in failed)
    failures = Failures(
        processed=len(failed) + sum(1 for i in items if i.status == "done"),
        failed=len(failed),
        reasons=[
            FailureReason(reason=reason, count=count)
            for reason, count in sorted(reasons.items(), key=lambda pair: (-pair[1], pair[0]))
        ],
    )

    times = [i.seconds for i in items if i.seconds is not None and _is_answered(i)]
    mean = sum(times) / len(times) if times else None
    timing = Timing(
        answered=len(times),
        mean_seconds=mean,
        inbox_photos=inbox_photos,
        projected_hours=(
            None if mean is None or inbox_photos is None else inbox_photos * mean / SECONDS_PER_HOUR
        ),
    )

    return Report(
        groups=groups,
        tags=_tag_stats(main),
        people_only=people_only,
        failures=failures,
        timing=timing,
        missing=sum(1 for i in items if i.status == "missing"),
        pending=sum(1 for i in items if i.status == "pending"),
    )
