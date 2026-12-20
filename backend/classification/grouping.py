"""Os grupos pelo tempo (D5): a mesma regra monta os grupos da entrada e os da Biblioteca."""

import hashlib
from collections.abc import Callable, Iterable, Sequence
from datetime import datetime, timedelta

import numpy as np

from .clustering import average_linkage

# O maior intervalo entre duas mídias seguidas do mesmo grupo. Medido na Biblioteca (D5), dar ao
# grupo a tag mais comum entre as mídias dele acerta quase o mesmo de 15 minutos a 12 horas de
# intervalo; 3 horas fica no meio dessa faixa.
GROUP_GAP = timedelta(hours=3)

# A maior distância média de cosseno (1 menos a similaridade) entre as mídias de um mesmo grupo pela
# imagem. Para o CLIP ViT-B/32, duas fotos do mesmo lugar e do mesmo momento ficam em torno de 0,1
# a 0,3; o valor inicial é um palpite, e o Medir acerto mostra o teto do agrupamento de cada corte.
GROUP_IMAGE_CUTOFF = 0.25


def split_by_gap[T](
    entries: Sequence[T],
    taken_at: Callable[[T], datetime | None],
    gap: timedelta = GROUP_GAP,
) -> list[list[T]]:
    """Em ordem de tempo, um intervalo maior que `gap` entre duas mídias seguidas abre outro grupo
    (o intervalo exatamente igual a `gap` ainda é o mesmo). A mídia sem data forma um grupo de uma,
    depois dos grupos com data; datas iguais ficam na ordem de `entries`."""
    dated = [entry for entry in entries if taken_at(entry) is not None]
    undated = [entry for entry in entries if taken_at(entry) is None]
    groups: list[list[T]] = []
    previous: datetime | None = None
    for entry in sorted(dated, key=lambda entry: taken_at(entry) or datetime.min):
        moment = taken_at(entry)
        assert moment is not None
        if groups and previous is not None and moment - previous <= gap:
            groups[-1].append(entry)
        else:
            groups.append([entry])
        previous = moment
    groups.extend([entry] for entry in undated)
    return groups


def group_signature(members: Iterable[tuple[int, str]]) -> str:
    """Identifica os membros e o conteúdo de cada um, na ordem do grupo: com a mesma assinatura, a
    resposta guardada continua valendo."""
    pairs = "\n".join(f"{item_id}:{content_hash}" for item_id, content_hash in members)
    return hashlib.sha256(pairs.encode()).hexdigest()


def _by_position[T](pieces: list[list[int]], members: Sequence[T]) -> list[list[T]]:
    """Cada pedaço em ordem de posição, e os pedaços pela posição do primeiro membro."""
    return [[members[position] for position in sorted(piece)] for piece in sorted(pieces, key=min)]


def _clusters_of[T](
    members: Sequence[T], vector_of: Callable[[T], np.ndarray | None], cutoff: float
) -> tuple[list[list[int]], list[int]]:
    """As posições de `members` que têm vetor, agrupadas pela imagem, e as posições que não têm."""
    vectors = {
        position: vector
        for position, member in enumerate(members)
        if (vector := vector_of(member)) is not None
    }
    without = [position for position in range(len(members)) if position not in vectors]
    if not vectors:
        return [], without
    vectored = list(vectors)
    stacked = np.stack([vectors[position] for position in vectored])
    clusters = average_linkage(stacked, cutoff)
    return [[vectored[index] for index in cluster] for cluster in clusters], without


def split_by_image[T](
    members: Sequence[T],
    vector_of: Callable[[T], np.ndarray | None],
    cutoff: float = GROUP_IMAGE_CUTOFF,
) -> list[list[T]]:
    """Divide um grupo pelo tempo nas cenas que as imagens mostram: as mídias que se parecem
    (ligação média, distância de cosseno até `cutoff`) ficam juntas.
    A mídia sem vetor segue no maior pedaço, o do primeiro em caso de empate; sem nenhum vetor,
    o grupo fica inteiro."""
    clusters, without = _clusters_of(members, vector_of, cutoff)
    if not clusters:
        return [list(members)]
    largest = max(clusters, key=len)
    largest.extend(without)
    return _by_position(clusters, members)


def cluster_by_image[T](
    members: Sequence[T],
    vector_of: Callable[[T], np.ndarray | None],
    cutoff: float = GROUP_IMAGE_CUTOFF,
) -> list[list[T]]:
    """Agrupa pela imagem mídias de qualquer data; a mídia sem vetor forma um grupo de uma."""
    clusters, without = _clusters_of(members, vector_of, cutoff)
    return _by_position([*clusters, *([position] for position in without)], members)


def group_by_time_and_image[T](
    entries: Sequence[T],
    *,
    taken_at: Callable[[T], datetime | None],
    vector_of: Callable[[T], np.ndarray | None],
    pooled: Callable[[T], bool],
    gap: timedelta = GROUP_GAP,
    cutoff: float = GROUP_IMAGE_CUTOFF,
) -> list[list[T]]:
    """Os grupos pelo tempo (D5), cada um dividido pela imagem (D14). A mídia que `pooled` marca
    (a baixada com vetor) e a sem data saem do grupo pelo tempo e se agrupam pela imagem com as
    parecidas de qualquer data; a sem vetor forma um grupo de uma.
    Os grupos saem do mais antigo ao mais novo, o sem data por último; dentro de um grupo, a
    mídia segue a ordem do tempo."""
    position = {id(entry): index for index, entry in enumerate(entries)}
    loose = [entry for entry in entries if taken_at(entry) is None or pooled(entry)]
    timed = [entry for entry in entries if taken_at(entry) is not None and not pooled(entry)]
    groups = [
        piece
        for group in split_by_gap(timed, taken_at, gap)
        for piece in split_by_image(group, vector_of, cutoff)
    ]
    for group in cluster_by_image(loose, vector_of, cutoff):
        groups.append(
            sorted(
                group,
                key=lambda entry: (
                    taken_at(entry) is None,
                    taken_at(entry) or datetime.min,
                    position[id(entry)],
                ),
            )
        )

    def starts(group: list[T]) -> tuple[bool, datetime, int]:
        moment = taken_at(group[0])
        return (moment is None, moment or datetime.min, position[id(group[0])])

    return sorted(groups, key=starts)
