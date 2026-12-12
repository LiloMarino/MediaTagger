from datetime import datetime
from pathlib import Path

from backend.classification.events_branch import effective_branch, score_branches
from backend.digikam.db import MediaItem


def media(image_id: int, taken: str | None, *tags: str) -> MediaItem:
    return MediaItem(
        id=image_id,
        kind="photo",
        path=Path(f"{image_id}.jpg"),
        tags=tags,
        taken_at=None if taken is None else datetime.fromisoformat(taken),
    )


SUGGESTIBLE = {"Evento/Natal", "Evento/Viagem", "Lugar/Praia", "Lugar/Serra", "Solto"}


def test_the_branch_with_the_most_media_per_day_wins() -> None:
    items = [
        # Evento: Natal tem 3 mídias em um dia e Viagem 2 em um dia, média 2,5 por dia.
        *[media(n, "2023-12-24T10:00", "Evento/Natal") for n in range(3)],
        *[media(10 + n, "2023-07-02T10:00", "Evento/Viagem") for n in range(2)],
        # Lugar: cada tag espalha as mídias em dias diferentes, média 1 por dia.
        media(20, "2023-01-01T10:00", "Lugar/Praia"),
        media(21, "2023-01-02T10:00", "Lugar/Praia"),
        media(22, "2023-02-01T10:00", "Lugar/Serra"),
    ]

    scores = score_branches(items, SUGGESTIBLE)

    assert [(s.branch, s.tags, s.media, s.media_per_day) for s in scores] == [
        ("Evento", 2, 5, 2.5),
        ("Lugar", 2, 3, 1.0),
    ]


def test_a_branch_needs_two_used_tags_and_the_media_without_date_is_ignored() -> None:
    items = [
        media(1, "2023-01-01T10:00", "Evento/Natal"),
        media(2, None, "Evento/Viagem"),
        media(3, "2023-01-01T10:00", "Solto"),
    ]

    assert score_branches(items, SUGGESTIBLE) == []


def test_the_confirmed_branch_wins_while_it_exists_in_the_tree_else_the_deduced_one() -> None:
    scores = score_branches(
        [
            media(1, "2023-12-24T10:00", "Evento/Natal"),
            media(2, "2023-07-02T10:00", "Evento/Viagem"),
        ],
        SUGGESTIBLE,
    )
    tree = {"Evento", "Lugar", "Evento/Natal"}

    assert effective_branch("Lugar", scores, tree) == "Lugar"
    assert effective_branch("Sumiu", scores, tree) == "Evento"
    assert effective_branch(None, scores, tree) == "Evento"
    assert effective_branch("", [], tree) is None
