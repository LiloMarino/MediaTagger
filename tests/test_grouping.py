from collections.abc import Sequence
from datetime import datetime, timedelta

from backend.classification.grouping import GROUP_GAP, group_signature, split_by_gap

START = datetime(2024, 6, 1, 10, 0)


def split(moments: Sequence[datetime | None]) -> list[list[int]]:
    entries = list(enumerate(moments))
    return [[number for number, _ in group] for group in split_by_gap(entries, lambda e: e[1])]


def test_a_gap_exactly_at_the_limit_stays_in_the_group_and_above_it_opens_another() -> None:
    moments = [START, START + GROUP_GAP, START + 2 * GROUP_GAP + timedelta(minutes=1)]

    assert split(moments) == [[0, 1], [2]]


def test_the_media_is_ordered_by_time_before_the_groups_are_cut() -> None:
    moments = [START + timedelta(days=1), START, START + timedelta(minutes=30)]

    assert split(moments) == [[1, 2], [0]]


def test_the_media_without_a_date_is_a_group_of_one_after_the_dated_ones() -> None:
    assert split([None, START, None, START + timedelta(minutes=5)]) == [[1, 3], [0], [2]]


def test_a_single_media_is_a_group_of_one() -> None:
    assert split([START]) == [[0]]
    assert split([]) == []


def test_the_signature_follows_the_members_and_their_content() -> None:
    base = group_signature([(1, "a"), (2, "b")])

    assert group_signature([(1, "a"), (2, "b")]) == base
    assert group_signature([(1, "a"), (2, "c")]) != base
    assert group_signature([(1, "a")]) != base
    assert group_signature([(1, "a"), (2, "b"), (3, "c")]) != base
