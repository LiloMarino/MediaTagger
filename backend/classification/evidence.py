"""Os candidatos de um grupo (D13): as tags que o acervo sugere sem olhar a imagem, cada uma com o
motivo, e a origem dos arquivos. O modelo de visão decide com eles na mão."""

from collections.abc import Collection, Mapping, Sequence
from pathlib import Path
from typing import Literal

import numpy as np
from pydantic import BaseModel

from ..inventory.photo import read_camera_data
from ..inventory.signals import is_messaging_by_name, is_screenshot_by_name
from ..media import MediaError
from ..mediafiles import media_kind
from ..similarity.embedder import EmbeddingError, ImageEmbedder
from ..similarity.index import Votes
from .calendar import CalendarEntry
from .mosaic import CellSource

# Quantas tags o voto das fotos parecidas entrega, e a parcela do voto a partir da qual o grupo
# que o modelo contradiz pede atenção.
SIMILAR_CANDIDATES = 3
STRONG_SHARE = 0.6
# Quantas mídias do grupo têm o EXIF aberto para saber se vieram de uma câmera.
ORIGIN_SAMPLE = 20
# Quantas mídias do grupo viram vetor de busca: as espaçadas pelo grupo, no máximo este tanto.
QUERY_LIMIT = 9

Origin = Literal["camera", "screenshot", "messaging"]
ORIGIN_TEXT: dict[Origin, str] = {
    "camera": "câmera",
    "screenshot": "captura de tela",
    "messaging": "aplicativo de mensagem",
}

Confidence = Literal["high", "medium", "low"]
AnswerKind = Literal["existing", "needs_complement", "new"]


class Candidate(BaseModel):
    """Uma tag que o acervo sugere para o grupo e por quê."""

    tag: str
    reasons: list[str]
    # A parcela do voto das fotos parecidas (0 a 1); nula na tag que não veio do voto.
    share: float | None = None


class AddedTag(BaseModel):
    """Uma tag nova que as fotos parecidas acrescentaram a um grupo já respondido e por quê."""

    tag: str
    # O motivo do voto (`level_zero_reason`), sem o nome da tag nova.
    reason: str


def query_vectors(
    embedder: ImageEmbedder,
    sources: Sequence[CellSource],
    *,
    single_video: bool,
    known: Mapping[int, np.ndarray] | None = None,
) -> list[tuple[int, np.ndarray]]:
    """Os vetores que representam o grupo na busca, cada um com a posição da mídia em `sources`:
    o quadro do meio do vídeo sozinho, ou até `QUERY_LIMIT` mídias espaçadas pelo grupo. A mídia
    que não abre fica de fora, e o modelo de embedding que falha encerra a lista. Em `known`
    (posição em `sources` -> vetor já gravado) a mídia usa o vetor guardado e só as outras passam
    pelo embedder."""
    if single_video:
        chosen = [len(sources) // 2]
    elif len(sources) <= QUERY_LIMIT:
        chosen = list(range(len(sources)))
    else:
        chosen = [position * len(sources) // QUERY_LIMIT for position in range(QUERY_LIMIT)]
    vectors: list[tuple[int, np.ndarray]] = []
    for position in chosen:
        if known is not None and position in known:
            vectors.append((position, known[position]))
            continue
        source = sources[position]
        if source is None:
            continue
        try:
            vectors.append((position, embedder.embed(source)))
        except MediaError:
            continue
        except EmbeddingError:
            break
    return vectors


def _years_text(years: Sequence[int]) -> str:
    texts = [str(year) for year in years]
    return texts[0] if len(texts) == 1 else f"{', '.join(texts[:-1])} e {texts[-1]}"


def _usage_reason(media: int) -> str:
    return f"{media} {'mídia tem' if media == 1 else 'mídias têm'} esta tag no acervo"


def build_candidates(
    votes: Votes,
    calendar: Sequence[CalendarEntry],
    usage: Mapping[str, int],
    *,
    allowed: Collection[str] | None = None,
    hidden_tag: str | None = None,
) -> list[Candidate]:
    """Os candidatos do grupo: as tags mais votadas pelas fotos parecidas e as do calendário, uma
    linha por tag com todos os motivos dela. A frequência da tag no acervo acompanha cada uma. Só
    tags de `allowed` (a lista que o modelo recebe, quando dada) viram candidatas, e a `hidden_tag`
    (o evento inédito simulado) nunca é."""
    by_tag: dict[str, Candidate] = {}
    for tag in votes.top(SIMILAR_CANDIDATES, skip=[hidden_tag] if hidden_tag else (), only=allowed):
        by_tag[tag] = Candidate(
            tag=tag,
            reasons=[f"{votes.counts[tag]} de {votes.neighbors} fotos parecidas têm esta tag"],
            share=round(votes.share(tag), 3),
        )
    for entry in calendar:
        if entry.tag == hidden_tag or (allowed is not None and entry.tag not in allowed):
            continue
        reason = f"perto desta data em {_years_text(entry.years)}"
        if entry.tag in by_tag:
            by_tag[entry.tag].reasons.append(reason)
        else:
            by_tag[entry.tag] = Candidate(tag=entry.tag, reasons=[reason])
    for tag, candidate in by_tag.items():
        if usage.get(tag, 0) > 0:
            candidate.reasons.append(_usage_reason(usage[tag]))
    return list(by_tag.values())


def level_zero_reason(tag: str, votes: Votes, queries: int) -> str:
    """De onde vem a tag do nível 0, com as contagens do voto: com uma consulta, "8 das 10 fotos
    mais parecidas têm X"; com várias, as vizinhas de todas somadas, "24 de 30 fotos parecidas
    (as mais próximas de 3 mídias do grupo) têm X"."""
    count, total = votes.counts[tag], votes.neighbors
    if queries == 1:
        return f"{count} das {total} fotos mais parecidas têm {tag}"
    return (
        f"{count} de {total} fotos parecidas (as mais próximas de {queries} mídias do grupo) "
        f"têm {tag}"
    )


def level_zero_candidates(votes: Votes, tag: str, queries: int) -> list[Candidate]:
    """Os candidatos da resposta do nível 0: as tags mais votadas, a líder com o motivo do nível 0
    e cada uma com a parcela do voto."""
    candidates = build_candidates(votes, [], {})
    for candidate in candidates:
        if candidate.tag == tag:
            candidate.reasons = [level_zero_reason(tag, votes, queries)]
    return candidates


def origin_of_name(path: str) -> Origin | None:
    if is_screenshot_by_name(path):
        return "screenshot"
    if is_messaging_by_name(path):
        return "messaging"
    return None


def file_origin(paths: Sequence[Path]) -> Origin | None:
    """De onde vêm os arquivos do grupo, quando metade ou mais deles tem a mesma origem: pelo nome
    (captura de tela, aplicativo de mensagem) ou pelo EXIF da foto (marca ou modelo da câmera)."""
    if not paths:
        return None
    counts: dict[Origin, int] = {"camera": 0, "screenshot": 0, "messaging": 0}
    checked = 0
    for path in paths:
        origin = origin_of_name(str(path))
        if origin is None and checked < ORIGIN_SAMPLE and media_kind(path.name) == "photo":
            checked += 1
            if read_camera_data(path):
                origin = "camera"
        if origin is not None:
            counts[origin] += 1
    top = max(counts, key=lambda origin: counts[origin])
    return top if counts[top] * 2 >= len(paths) else None


def attention_reason(
    *,
    kind: AnswerKind,
    tag: str | None,
    confidence: Confidence,
    missing: str,
    model_note: str,
    candidates: Collection[Candidate],
) -> str | None:
    """Por que o grupo precisa de atenção, ou `None` quando está pronto para aprovar: confiança
    baixa, falta de complemento, tag nova, ou o modelo escolheu uma tag diferente da que as fotos
    parecidas apontam com parcela forte do voto. O motivo do próprio modelo acompanha os demais."""
    reasons: list[str] = []
    if confidence == "low":
        reasons.append("o modelo tem pouca confiança")
    if kind == "needs_complement":
        reasons.append(f"falta um complemento: {missing}" if missing else "falta um complemento")
    if kind == "new":
        reasons.append("o modelo propõe uma tag nova")
    voted = [candidate for candidate in candidates if candidate.share is not None]
    if voted and kind != "new":
        leader = max(voted, key=lambda candidate: candidate.share or 0.0)
        if (leader.share or 0.0) >= STRONG_SHARE and leader.tag != tag:
            percent = round((leader.share or 0.0) * 100)
            reasons.append(f"as fotos parecidas apontam para {leader.tag} ({percent}% do voto)")
    if not reasons:
        return None
    if model_note:
        reasons.append(model_note)
    text = "; ".join(reasons)
    return text[0].upper() + text[1:]
