"""A parecença entre o nome que o modelo propôs e o nome que quem usa deu à tag."""

import math

import httpx

from .. import llm


def leaf_name(tag_path: str) -> str:
    """O último segmento do caminho: `Evento/Natal` é `Natal`."""
    return tag_path.rsplit("/", 1)[-1]


def cosine(first: list[float], second: list[float]) -> float | None:
    """De -1 a 1: 1 é o mesmo sentido, 0 é nada a ver. Sem resposta para vetor nulo ou de
    tamanhos diferentes."""
    if len(first) != len(second):
        return None
    norms = math.sqrt(sum(x * x for x in first)) * math.sqrt(sum(y * y for y in second))
    if norms == 0:
        return None
    dot = sum(x * y for x, y in zip(first, second, strict=True))
    return max(-1.0, min(1.0, dot / norms))


def name_similarity(
    base_url: str,
    *,
    embedding_model: str,
    proposed_name: str,
    expected_tag: str,
    timeout: float,
    transport: httpx.BaseTransport | None,
) -> float | None:
    """O cosseno entre os embeddings do nome proposto e do nome-folha da tag que o grupo tem de
    verdade; `None` quando o servidor não devolveu os vetores."""
    try:
        proposed, expected = llm.embed_texts(
            base_url,
            model=embedding_model,
            texts=[proposed_name, leaf_name(expected_tag)],
            timeout=timeout,
            transport=transport,
        )
    except (llm.LlmError, ValueError):
        return None
    return cosine(proposed, expected)
