import numpy as np
import pytest

from backend.classification.clustering import average_linkage, cosine_distances


def unit(rows: np.ndarray) -> np.ndarray:
    return rows / np.linalg.norm(rows, axis=1, keepdims=True)


def naive_average_linkage(vectors: np.ndarray, cutoff: float) -> list[list[int]]:
    """A referência lenta: junta sempre o par de grupos de menor distância média, até passar do
    corte."""
    distances = cosine_distances(vectors)
    np.fill_diagonal(distances, 0.0)
    clusters = [[index] for index in range(len(vectors))]
    while len(clusters) > 1:
        best: tuple[float, int, int] | None = None
        for left in range(len(clusters)):
            for right in range(left + 1, len(clusters)):
                mean = float(distances[np.ix_(clusters[left], clusters[right])].mean())
                if best is None or mean < best[0]:
                    best = (mean, left, right)
        assert best is not None
        if best[0] > cutoff:
            break
        _, left, right = best
        clusters[left] = sorted(clusters[left] + clusters[right])
        del clusters[right]
    return sorted(clusters, key=lambda cluster: cluster[0])


def test_the_distance_is_one_minus_the_cosine_and_the_diagonal_is_apart() -> None:
    vectors = unit(np.array([[1.0, 0.0], [0.0, 1.0], [1.0, 1.0]]))

    distances = cosine_distances(vectors)

    assert distances[0, 1] == pytest.approx(1.0)
    assert distances[0, 2] == pytest.approx(1 - 1 / np.sqrt(2))
    assert np.isinf(np.diag(distances)).all()


def test_obvious_points_form_their_own_groups() -> None:
    vectors = unit(np.array([[1.0, 0.0], [0.0, 1.0], [1.0, 0.01], [0.01, 1.0], [0.99, 0.0]]))

    assert average_linkage(vectors, 0.1) == [[0, 2, 4], [1, 3]]


def test_nothing_joins_beyond_the_cutoff_and_everything_joins_within_it() -> None:
    vectors = unit(np.array([[1.0, 0.0], [0.0, 1.0], [1.0, 1.0]]))

    assert average_linkage(vectors, 0.05) == [[0], [1], [2]]
    assert average_linkage(vectors, 1.5) == [[0, 1, 2]]


def test_empty_and_single_inputs() -> None:
    assert average_linkage(np.zeros((0, 3)), 0.5) == []
    assert average_linkage(unit(np.array([[1.0, 2.0, 3.0]])), 0.5) == [[0]]


@pytest.mark.parametrize("seed", range(8))
@pytest.mark.parametrize("cutoff", [0.1, 0.3, 0.6, 1.0])
def test_it_matches_the_naive_average_linkage(seed: int, cutoff: float) -> None:
    rng = np.random.default_rng(seed)
    centers = rng.normal(size=(4, 6))
    points = centers[rng.integers(0, 4, size=25)] + rng.normal(scale=0.4, size=(25, 6))
    vectors = unit(points)

    assert average_linkage(vectors, cutoff) == naive_average_linkage(vectors, cutoff)
