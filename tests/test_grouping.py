from collections.abc import Sequence
from datetime import datetime, timedelta

import numpy as np

from backend.classification.grouping import (
    GROUP_GAP,
    cluster_by_image,
    group_by_time_and_image,
    group_signature,
    split_by_gap,
    split_by_image,
)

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


RED = np.array([1.0, 0.0], dtype=np.float32)
BLUE = np.array([0.0, 1.0], dtype=np.float32)
Scene = tuple[int, datetime | None, np.ndarray | None, bool]


def scene_split(vectors: Sequence[np.ndarray | None]) -> list[list[int]]:
    return split_by_image(list(range(len(vectors))), lambda number: vectors[number])


def test_a_group_splits_into_the_scenes_the_images_show() -> None:
    assert scene_split([RED, BLUE, RED, BLUE]) == [[0, 2], [1, 3]]


def test_the_media_without_a_vector_stays_with_the_largest_piece() -> None:
    assert scene_split([RED, BLUE, BLUE, None]) == [[0], [1, 2, 3]]


def test_the_media_without_a_vector_joins_the_first_piece_on_a_tie() -> None:
    assert scene_split([RED, BLUE, None]) == [[0, 2], [1]]


def test_a_group_without_any_vector_stays_whole() -> None:
    assert scene_split([None, None, None]) == [[0, 1, 2]]


def test_pooling_by_the_image_leaves_the_media_without_a_vector_alone() -> None:
    vectors = [RED, None, RED, None]

    pieces = cluster_by_image(list(range(4)), lambda number: vectors[number])

    assert pieces == [[0, 2], [1], [3]]


def grouped(entries: Sequence[Scene]) -> list[list[int]]:
    groups = group_by_time_and_image(
        entries,
        taken_at=lambda entry: entry[1],
        vector_of=lambda entry: entry[2],
        pooled=lambda entry: entry[3],
    )
    return [[entry[0] for entry in group] for group in groups]


def test_pooled_and_undated_media_leave_the_time_group_and_join_by_the_image() -> None:
    entries: list[Scene] = [
        (0, START, RED, False),
        (1, START + timedelta(minutes=5), RED, False),
        (2, START + timedelta(days=3), RED, True),
        (3, None, RED, False),
        (4, START + timedelta(days=9), BLUE, True),
    ]

    assert grouped(entries) == [[0, 1], [2, 3], [4]]


def test_the_groups_come_from_the_oldest_to_the_newest_with_the_undated_last() -> None:
    entries: list[Scene] = [
        (0, START + timedelta(days=2), RED, False),
        (1, START, BLUE, False),
        (2, None, None, False),
    ]

    assert grouped(entries) == [[1], [0], [2]]
