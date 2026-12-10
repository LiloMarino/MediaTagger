from collections import Counter
from collections.abc import Sequence
from itertools import count

from mediatagger.evaluation.sampling import Candidate, draw_sample

_ids = count(1)


def photos(tag: str, amount: int, *, extra: Sequence[str] = ()) -> list[Candidate]:
    return [Candidate(next(_ids), "main", (tag, *extra)) for _ in range(amount)]


def people_photos(amount: int) -> list[Candidate]:
    return [Candidate(next(_ids), "people_only", ()) for _ in range(amount)]


def per_tag(sample: Sequence[Candidate]) -> Counter[str]:
    return Counter(tag for candidate in sample for tag in candidate.tags)


def test_strata_get_the_minimum_or_all_their_photos_when_the_sample_fits() -> None:
    rare, medium, common = photos("Rara", 1), photos("Media", 3), photos("Comum", 50)

    sample = draw_sample([*rare, *medium, *common], size=15, seed=1)

    tags = per_tag(sample)
    assert tags["Rara"] == 1
    assert tags["Media"] == 3
    assert tags["Comum"] >= 5
    assert len(sample) == 15


def test_a_photo_counts_for_every_tag_it_has() -> None:
    shared = [Candidate(next(_ids), "main", ("A", "B")) for _ in range(5)]
    others = photos("C", 25)

    sample = draw_sample([*shared, *others], size=15, seed=3)

    # As 5 fotos com A e B bastam para os dois estratos, sem sortear de novo para o B.
    assert {c.image_id for c in shared} <= {c.image_id for c in sample}
    assert per_tag(sample)["B"] == 5
    assert per_tag(sample)["C"] >= 5
    assert len(sample) == 15


def test_the_people_only_group_is_a_stratum_with_the_minimum() -> None:
    candidates = [*photos("Evento", 40), *people_photos(30)]

    sample = draw_sample(candidates, size=20, seed=1)

    assert sum(c.group == "people_only" for c in sample) == 5
    assert len(sample) == 20


def test_the_minimum_drops_until_the_sample_fits_and_stays_at_one_at_least() -> None:
    candidates = [photo for tag in ("A", "B", "C", "D") for photo in photos(tag, 20)]

    sample = draw_sample(candidates, size=8, seed=1)

    # 5, 4 e 3 por estrato não cabem em 8 fotos com 4 estratos; com 2 cabe.
    assert per_tag(sample) == {"A": 2, "B": 2, "C": 2, "D": 2}


def test_a_sample_smaller_than_the_number_of_strata_takes_one_photo_of_the_rarest() -> None:
    candidates = [
        photo for amount, tag in enumerate("ABCDEF", start=1) for photo in photos(tag, amount)
    ]

    sample = draw_sample(candidates, size=3, seed=1)

    assert per_tag(sample) == {"A": 1, "B": 1, "C": 1}


def test_the_rest_of_the_sample_never_comes_from_the_people_only_group() -> None:
    candidates = [*photos("Evento", 3), *people_photos(30)]

    sample = draw_sample(candidates, size=20, seed=1)

    # O mínimo dá 3 do Evento e 5 de só pessoas; o resto não tem de onde vir no grupo principal.
    assert sum(c.group == "people_only" for c in sample) == 5
    assert len(sample) == 8


def test_the_rest_follows_the_proportion_of_the_collection() -> None:
    candidates = [*photos("Rara", 6), *photos("Comum", 300)]

    sample = draw_sample(candidates, size=100, seed=1)

    tags = per_tag(sample)
    assert tags["Rara"] < 20
    assert tags["Comum"] > 80
    assert len(sample) == 100


def test_the_same_seed_gives_the_same_sample_and_another_seed_a_different_one() -> None:
    candidates = [*photos("A", 60), *photos("B", 60)]

    first = draw_sample(candidates, size=30, seed=42)
    again = draw_sample(list(reversed(candidates)), size=30, seed=42)
    other = draw_sample(candidates, size=30, seed=43)

    assert [c.image_id for c in first] == [c.image_id for c in again]
    assert [c.image_id for c in first] != [c.image_id for c in other]


def test_a_sample_larger_than_the_collection_takes_every_photo_once() -> None:
    candidates = [*photos("A", 4), *people_photos(2)]

    sample = draw_sample(candidates, size=200, seed=1)

    assert sorted(c.image_id for c in sample) == sorted(c.image_id for c in candidates)


def test_no_candidates_give_an_empty_sample() -> None:
    assert draw_sample([], size=200, seed=1) == []
