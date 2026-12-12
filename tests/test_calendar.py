from datetime import date, datetime
from pathlib import Path

from backend.classification.calendar import CalendarIndex, day_of_year
from backend.digikam.db import MediaItem

NATAL = "Evento/Natal"
FERIAS = "Evento/Férias"


def media(image_id: int, taken: str, *tags: str) -> MediaItem:
    return MediaItem(
        id=image_id,
        kind="photo",
        path=Path(f"{image_id}.jpg"),
        tags=tags,
        taken_at=datetime.fromisoformat(taken),
    )


def test_a_leap_day_counts_as_the_28th_so_the_year_has_365_days() -> None:
    assert day_of_year(date(2024, 2, 29)) == day_of_year(date(2023, 2, 28)) == 59
    assert day_of_year(date(2024, 12, 31)) == day_of_year(date(2023, 12, 31)) == 365


def test_the_window_is_seven_days_to_each_side_in_other_years() -> None:
    index = CalendarIndex.build(
        [
            media(1, "2022-06-08T10:00", NATAL),
            media(2, "2023-05-25T10:00", NATAL),
            media(3, "2021-06-09T10:00", FERIAS),
            media(4, "2021-05-24T10:00", FERIAS),
        ],
        "Evento",
    )

    entries = index.for_span(datetime(2024, 6, 1, 10), datetime(2024, 6, 1, 12))

    # 8 de junho e 25 de maio estão a 7 dias; 9 de junho e 24 de maio estão a 8.
    assert [(e.tag, e.media, e.years) for e in entries] == [(NATAL, 2, [2022, 2023])]


def test_the_window_wraps_around_the_new_year() -> None:
    index = CalendarIndex.build([media(1, "2023-12-28T10:00", NATAL)], "Evento")

    entries = index.for_span(datetime(2025, 1, 3, 9), datetime(2025, 1, 3, 9))

    assert [(e.tag, e.years) for e in entries] == [(NATAL, [2023])]


def test_the_years_the_group_covers_are_left_out_so_the_own_group_never_counts() -> None:
    index = CalendarIndex.build(
        [media(1, "2024-06-01T09:00", NATAL), media(2, "2023-06-02T09:00", FERIAS)], "Evento"
    )

    entries = index.for_span(datetime(2024, 6, 1, 10), datetime(2024, 6, 1, 12))

    assert [(e.tag, e.years) for e in entries] == [(FERIAS, [2023])]


def test_only_tags_of_the_branch_count_and_the_five_most_numerous_come_first() -> None:
    items = [media(1, "2023-06-01T10:00", "Lugar/Praia")]
    for number in range(6):
        items += [
            media(10 * number + n, "2023-06-01T10:00", f"Evento/T{number}")
            for n in range(number + 1)
        ]
    index = CalendarIndex.build(items, "Evento")

    entries = index.for_span(datetime(2024, 6, 1, 10), datetime(2024, 6, 1, 10))

    assert [e.tag for e in entries] == [
        "Evento/T5",
        "Evento/T4",
        "Evento/T3",
        "Evento/T2",
        "Evento/T1",
    ]
    assert [e.media for e in entries] == [6, 5, 4, 3, 2]


def test_a_group_with_no_date_or_an_index_with_no_branch_has_no_calendar() -> None:
    index = CalendarIndex.build([media(1, "2023-06-01T10:00", NATAL)], "Evento")

    assert index.for_span(None, None) == []
    assert (
        CalendarIndex.build([media(1, "2023-06-01T10:00", NATAL)], None).for_span(
            datetime(2024, 6, 1), datetime(2024, 6, 1)
        )
        == []
    )
