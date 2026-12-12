from backend.evaluation.models import EvalGroup, EvalItem
from backend.evaluation.report import GroupRows, compute_report, received_tag

NATAL = "Evento/Natal"
COMIDA = "Conteúdo/Comida"


def media(true_tags: list[str], content_tag: str | None = None) -> EvalItem:
    return EvalItem(
        group_id=1,
        digikam_image_id=1,
        path="foto.jpg",
        true_tags=true_tags,
        content_tag=content_tag,
    )


def group(
    items: list[EvalItem],
    *,
    tag: str | None = None,
    new_tag: dict[str, str] | None = None,
    status: str = "done",
    seconds: float | None = 2.0,
    calls: int | None = 1,
    reason: str | None = None,
    raw_text: str | None = None,
) -> GroupRows:
    return GroupRows(
        EvalGroup(
            run_id=1,
            calendar=[],
            status=status,
            group_tag=tag,
            new_tag=new_tag,
            calls=calls,
            seconds=seconds,
            failure_reason=reason,
            raw_text=raw_text,
        ),
        items,
    )


# --- a tag que a mídia receberia --------------------------------------------------------------


def test_the_media_receives_its_content_tag_when_it_deviates_else_the_group_tag() -> None:
    rows = group([media([NATAL]), media([COMIDA], content_tag=COMIDA)], tag=NATAL)

    assert [received_tag(rows.group, item) for item in rows.items] == [NATAL, COMIDA]


def test_the_media_of_a_new_tag_or_none_of_these_group_receives_nothing() -> None:
    rows = group([media([NATAL])], new_tag={"branch": "Evento", "name": "Páscoa"})

    assert received_tag(rows.group, rows.items[0]) is None


# --- o acerto e o teto ------------------------------------------------------------------------


def test_accuracy_and_ceiling_in_a_case_worked_by_hand() -> None:
    # Grupo 1: o modelo dá Natal; as 3 mídias têm Natal. 3 acertos, teto 3.
    first = group([media([NATAL]), media([NATAL]), media([NATAL, COMIDA])], tag=NATAL)
    # Grupo 2: o modelo dá Comida; 2 mídias têm Comida e 1 tem Natal. 2 acertos, teto 2.
    second = group([media([COMIDA]), media([COMIDA]), media([NATAL])], tag=COMIDA)
    # Grupo 3: o modelo dá Comida; as 2 mídias têm Natal. 0 acertos, teto 2.
    third = group([media([NATAL]), media([NATAL])], tag=COMIDA)
    # Grupo 4: o modelo dá Natal e marca a segunda mídia como Comida. 2 acertos, teto 1.
    fourth = group([media([NATAL]), media([COMIDA], content_tag=COMIDA)], tag=NATAL)
    # Grupo 5: nenhuma destas; 0 acertos, teto 1.
    fifth = group([media([NATAL])])

    report = compute_report([first, second, third, fourth, fifth])

    assert (report.accuracy.hits, report.accuracy.total) == (7, 11)
    assert (report.ceiling.hits, report.ceiling.total) == (9, 11)
    assert (
        report.groups.total,
        report.groups.tag,
        report.groups.new_tag,
        report.groups.none_of_these,
    ) == (5, 4, 0, 1)
    by_tag = {stat.tag: stat for stat in report.tags}
    assert (by_tag[NATAL].with_tag, by_tag[NATAL].given, by_tag[NATAL].hits) == (8, 4, 4)
    assert (by_tag[COMIDA].with_tag, by_tag[COMIDA].given, by_tag[COMIDA].hits) == (4, 6, 3)
    assert [stat.tag for stat in report.tags] == [COMIDA, NATAL]


def test_the_ceiling_counts_the_most_common_tag_among_the_media_of_the_group() -> None:
    rows = group([media([NATAL, COMIDA]), media([COMIDA]), media([NATAL])], tag=NATAL)

    report = compute_report([rows])

    assert (report.ceiling.hits, report.ceiling.total) == (2, 3)


def test_a_group_of_a_new_tag_counts_media_without_hits() -> None:
    rows = group([media([NATAL])], new_tag={"branch": "Evento", "name": "Páscoa"})

    report = compute_report([rows])

    assert (report.accuracy.hits, report.accuracy.total) == (0, 1)
    assert (report.groups.new_tag, report.groups.none_of_these) == (1, 0)


# --- falhas, pendentes e o tempo --------------------------------------------------------------


def test_failed_and_pending_groups_stay_out_of_accuracy_and_ceiling() -> None:
    done = group([media([NATAL])], tag=NATAL)
    failed = group([media([NATAL])], status="failed", reason="erro HTTP 500", raw_text="quebrou")
    waiting = group([media([NATAL])], status="pending", seconds=None, calls=None)

    report = compute_report([done, failed, waiting])

    assert (report.accuracy.hits, report.accuracy.total) == (1, 1)
    assert (report.ceiling.hits, report.ceiling.total) == (1, 1)
    assert (report.failures.processed, report.failures.failed) == (2, 1)
    assert [(r.reason, r.count) for r in report.failures.reasons] == [("erro HTTP 500", 1)]
    assert report.pending == 1


def test_the_calls_are_summed_over_the_processed_groups() -> None:
    rows = [
        group([media([NATAL])], tag=NATAL, calls=2),
        group([media([NATAL])], tag=NATAL, calls=3),
    ]

    assert compute_report(rows).calls == 5


def test_the_time_per_media_projects_the_inbox_and_ignores_a_failure_before_the_server() -> None:
    answered = group([media([NATAL]), media([NATAL])], tag=NATAL, seconds=4.0)
    refused = group([media([NATAL])], status="failed", reason="erro HTTP 500", raw_text="x")
    before_server = group([media([NATAL])], status="failed", reason="sem imagem", seconds=0.1)

    report = compute_report([answered, refused, before_server], inbox_photos=3600)

    # 4 s no grupo de 2 mídias e 2 s na falha que o servidor respondeu: 6 s em 3 mídias, 2 s por
    # mídia; 3600 fotos levariam 7200 s, ou 2 horas.
    assert report.timing.answered_groups == 2
    assert report.timing.media == 3
    assert report.timing.seconds_per_media == 2.0
    assert report.timing.inbox_photos == 3600
    assert report.timing.projected_hours == 2.0


def test_an_empty_run_has_no_time_and_no_projection() -> None:
    report = compute_report([group([media([NATAL])], status="pending", seconds=None)])

    assert report.timing.seconds_per_media is None
    assert report.timing.projected_hours is None
    assert (report.accuracy.hits, report.accuracy.total) == (0, 0)
