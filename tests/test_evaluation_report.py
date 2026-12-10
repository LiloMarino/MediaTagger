import pytest

from mediatagger.evaluation.models import EvalItem
from mediatagger.evaluation.report import classify_photo, compute_report
from mediatagger.llm import NONE_OF_THESE


def item(
    true_tags: list[str],
    said: list[str] | None,
    *,
    group: str = "main",
    status: str = "done",
    seconds: float | None = 2.0,
    reason: str | None = None,
    raw_text: str | None = None,
) -> EvalItem:
    return EvalItem(
        run_id=1,
        digikam_image_id=1,
        path="foto.jpg",
        item_group=group,
        true_tags=true_tags,
        status=status,
        suggested_tags=said,
        seconds=seconds,
        failure_reason=reason,
        raw_text=raw_text,
    )


# --- os quatro grupos -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("true_tags", "said", "expected"),
    [
        (["Evento/Natal"], ["Evento/Natal"], "correct"),
        (["Evento/Natal", "Comida"], ["Comida", "Evento/Natal"], "correct"),
        (["Evento/Natal", "Comida"], ["Evento/Natal"], "incomplete"),
        (["Evento/Natal"], ["Evento/Natal", "Praia"], "wrong_tag"),
        (["Evento/Natal"], ["Praia"], "wrong_tag"),
        (["Evento/Natal"], [NONE_OF_THESE], "none_of_these"),
    ],
)
def test_each_photo_falls_in_exactly_one_group(
    true_tags: list[str], said: list[str], expected: str
) -> None:
    assert classify_photo(true_tags, said) == expected


def test_a_wrong_tag_next_to_a_right_one_is_wrong() -> None:
    assert classify_photo(["Evento/Natal"], ["Evento/Natal", "Praia"]) == "wrong_tag"


def test_none_of_these_on_a_photo_with_two_tags_is_the_undue_none() -> None:
    assert classify_photo(["Evento/Natal", "Comida"], [NONE_OF_THESE]) == "none_of_these"


def test_the_comparison_is_by_exact_tag() -> None:
    assert classify_photo(["Evento/Natal"], ["Evento"]) == "wrong_tag"


def test_the_groups_count_only_the_main_group_photos_with_a_valid_answer() -> None:
    items = [
        item(["A"], ["A"]),
        item(["A"], ["A", "B"]),
        item(["A", "B"], ["A"]),
        item(["A"], [NONE_OF_THESE]),
        item(["A"], None, status="failed", reason="resposta fora do esquema", seconds=1.0),
        item(["A"], None, status="missing", seconds=None),
        item([], [NONE_OF_THESE], group="people_only"),
        item(["A"], None, status="pending", seconds=None),
    ]

    groups = compute_report(items).groups

    assert (groups.total, groups.correct, groups.wrong_tag) == (4, 1, 1)
    assert (groups.incomplete, groups.none_of_these) == (1, 1)


# --- por tag --------------------------------------------------------------------------------


def test_per_tag_counts_the_photos_with_the_tag_and_the_times_the_model_said_it() -> None:
    items = [
        item(["A"], ["A"]),
        item(["A"], ["A", "B"]),
        item(["A", "B"], ["B"]),
        item(["B"], ["A"]),
    ]

    stats = {stat.tag: stat for stat in compute_report(items).tags}

    # A: 3 fotos têm A, o modelo disse A em 2; disse A 3 vezes, 2 estavam certas.
    assert (stats["A"].with_tag, stats["A"].hits, stats["A"].said) == (3, 2, 3)
    # B: 2 fotos têm B, o modelo disse B em 1; disse B 2 vezes, 1 estava certa.
    assert (stats["B"].with_tag, stats["B"].hits, stats["B"].said) == (2, 1, 2)


def test_a_tag_only_the_model_said_appears_with_no_photo_that_has_it() -> None:
    stats = {stat.tag: stat for stat in compute_report([item(["A"], ["A", "Z"])]).tags}

    assert (stats["Z"].with_tag, stats["Z"].said, stats["Z"].hits) == (0, 1, 0)


def test_none_of_these_is_not_a_tag_in_the_per_tag_counts() -> None:
    tags = compute_report([item(["A"], [NONE_OF_THESE])]).tags

    assert [stat.tag for stat in tags] == ["A"]


def test_failures_missing_and_people_only_stay_out_of_the_per_tag_counts() -> None:
    items = [
        item(["A"], None, status="failed", reason="tempo esgotado", seconds=None),
        item(["A"], None, status="missing", seconds=None),
        item([], ["A"], group="people_only"),
    ]

    assert compute_report(items).tags == []


# --- só pessoas -----------------------------------------------------------------------------


def test_people_only_line_counts_none_of_these_and_the_invented_tags() -> None:
    items = [
        item([], [NONE_OF_THESE], group="people_only"),
        item([], [NONE_OF_THESE], group="people_only"),
        item([], ["Praia"], group="people_only"),
        item([], ["Praia", "Comida"], group="people_only"),
        item([], None, group="people_only", status="failed", reason="x", seconds=1.0),
    ]

    people_only = compute_report(items).people_only

    assert (people_only.total, people_only.none_of_these) == (4, 2)
    assert [(t.tag, t.count) for t in people_only.invented] == [("Praia", 2), ("Comida", 1)]


# --- falhas, ausentes e pendentes -----------------------------------------------------------


def test_failures_are_grouped_by_reason_and_counted_against_the_processed_photos() -> None:
    items = [
        item(["A"], ["A"]),
        item(["A"], None, status="failed", reason="tempo esgotado", seconds=300.0),
        item(["A"], None, status="failed", reason="tempo esgotado", seconds=300.0),
        item(["A"], None, status="failed", reason="resposta fora do esquema", raw_text="x"),
        item(["A"], None, status="missing", seconds=None),
        item(["A"], None, status="pending", seconds=None),
    ]

    report = compute_report(items)

    assert (report.failures.processed, report.failures.failed) == (4, 3)
    assert [(r.reason, r.count) for r in report.failures.reasons] == [
        ("tempo esgotado", 2),
        ("resposta fora do esquema", 1),
    ]
    assert (report.missing, report.pending) == (1, 1)


# --- tempo e projeção -----------------------------------------------------------------------


def test_the_mean_time_counts_only_the_calls_the_server_answered() -> None:
    items = [
        item(["A"], ["A"], seconds=4.0),
        item(["A"], ["A"], seconds=6.0),
        # Respondeu, mas a resposta não serviu: o tempo vale.
        item(["A"], None, status="failed", reason="fora", seconds=8.0, raw_text="texto"),
        # Sem resposta do servidor (tempo esgotado): fica fora da média.
        item(["A"], None, status="failed", reason="tempo esgotado", seconds=300.0),
        # Foto que nem abriu como imagem: não houve chamada.
        item(["A"], None, status="failed", reason="não abre", seconds=None),
    ]

    timing = compute_report(items).timing

    assert timing.answered == 3
    assert timing.mean_seconds == pytest.approx(6.0)


def test_the_projection_is_the_inbox_photos_times_the_mean_in_hours() -> None:
    report = compute_report([item(["A"], ["A"], seconds=9.8)], inbox_photos=4350)

    assert report.timing.inbox_photos == 4350
    assert report.timing.projected_hours == pytest.approx(4350 * 9.8 / 3600)


def test_without_an_answered_call_or_an_inbox_there_is_no_projection() -> None:
    assert compute_report([], inbox_photos=100).timing.projected_hours is None
    assert compute_report([item(["A"], ["A"])]).timing.projected_hours is None


def test_a_partial_run_has_a_report_of_what_was_processed() -> None:
    items = [item(["A"], ["A"]), item(["A"], None, status="pending", seconds=None)]

    report = compute_report(items)

    assert (report.groups.total, report.pending) == (1, 1)
