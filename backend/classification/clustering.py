"""O agrupamento aglomerativo de ligação média (average linkage) sobre a distância de cosseno, em
numpy: sem dependência nova e com a matriz de distâncias na memória (O(n²) de tempo e de espaço)."""

import numpy as np

# A distância de cosseno entre dois vetores de norma 1 é 1 menos o produto interno.
_NO_LINK = np.inf


def cosine_distances(vectors: np.ndarray) -> np.ndarray:
    """A matriz de distâncias de cosseno (1 - similaridade) entre vetores de norma 1, com a
    diagonal em infinito: um vetor nunca é o vizinho de si mesmo."""
    matrix = np.asarray(vectors, dtype=np.float64)
    distances = np.clip(1.0 - matrix @ matrix.T, 0.0, None)
    np.fill_diagonal(distances, _NO_LINK)
    return distances


def average_linkage(vectors: np.ndarray, cutoff: float) -> list[list[int]]:
    """Os grupos de índices de `vectors` (linhas de norma 1): dois grupos se juntam enquanto a
    distância média entre os vetores de um e de outro é no máximo `cutoff`. Cada grupo sai em
    ordem crescente de índice e os grupos, pelo menor índice de cada um.

    É a cadeia de vizinhos mais próximos: segue de vizinho em vizinho até achar dois grupos que são
    o vizinho mais próximo um do outro e os junta. A ligação média é redutível (juntar dois grupos
    nunca aproxima o novo grupo de um terceiro mais do que os dois já estavam), então a cadeia
    segue valendo depois de cada junção, e o resultado é o mesmo da junção global do par mais
    próximo. A distância do grupo novo aos demais sai da média ponderada pelo tamanho
    (Lance-Williams).
    O par vizinho um do outro acima do corte nunca se junta a ninguém: os dois saem da disputa."""
    count = len(vectors)
    if count == 0:
        return []
    distances = cosine_distances(vectors)
    sizes = np.ones(count, dtype=np.float64)
    members: list[list[int] | None] = [[index] for index in range(count)]
    finished: list[list[int]] = []
    chain: list[int] = []
    active = count
    while active:
        if not chain:
            chain.append(next(index for index, group in enumerate(members) if group is not None))
        tip = chain[-1]
        row = distances[tip]
        nearest = int(np.argmin(row))
        # Num empate, o grupo anterior da cadeia é o vizinho: a cadeia não gira em círculo.
        if len(chain) > 1 and row[chain[-2]] <= row[nearest]:
            nearest = chain[-2]
        if row[nearest] == _NO_LINK:
            _retire(distances, members, finished, tip)
            chain.pop()
            active -= 1
            continue
        if len(chain) > 1 and nearest == chain[-2]:
            chain.pop()
            chain.pop()
            if distances[tip, nearest] > cutoff:
                _retire(distances, members, finished, tip)
                _retire(distances, members, finished, nearest)
                active -= 2
                continue
            _merge(distances, sizes, members, keep=nearest, drop=tip)
            active -= 1
            continue
        chain.append(nearest)
    return sorted((sorted(group) for group in finished), key=lambda group: group[0])


def _retire(
    distances: np.ndarray, members: list[list[int] | None], finished: list[list[int]], index: int
) -> None:
    group = members[index]
    assert group is not None
    finished.append(group)
    members[index] = None
    distances[index, :] = _NO_LINK
    distances[:, index] = _NO_LINK


def _merge(
    distances: np.ndarray,
    sizes: np.ndarray,
    members: list[list[int] | None],
    *,
    keep: int,
    drop: int,
) -> None:
    kept, dropped = members[keep], members[drop]
    assert kept is not None and dropped is not None
    merged = (sizes[keep] * distances[keep] + sizes[drop] * distances[drop]) / (
        sizes[keep] + sizes[drop]
    )
    merged[keep] = _NO_LINK
    merged[drop] = _NO_LINK
    distances[keep, :] = merged
    distances[:, keep] = merged
    distances[drop, :] = _NO_LINK
    distances[:, drop] = _NO_LINK
    sizes[keep] += sizes[drop]
    kept.extend(dropped)
    members[drop] = None
