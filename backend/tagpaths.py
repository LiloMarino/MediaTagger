"""O caminho de uma tag ("Ramo/Nome"): a regra única de forma, tamanho e comparação que a
classificação, a revisão e a avaliação compartilham."""

import re
import unicodedata
from collections.abc import Iterable

# Cada segmento do caminho tem de 1 a MAX_SEGMENT_LENGTH caracteres.
MAX_SEGMENT_LENGTH = 60
MIN_SEGMENTS = 2

_SPACES = re.compile(r"\s+")


def _normalize_segment(segment: str) -> str:
    decomposed = unicodedata.normalize("NFKD", segment)
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return _SPACES.sub(" ", plain).strip().casefold()


def normalize_tag_path(path: str) -> str:
    """A chave de comparação do caminho: cada segmento sem acento, em minúsculas e com os espaços
    colapsados e aparados."""
    return "/".join(_normalize_segment(segment) for segment in path.split("/"))


def clean_tag_path(path: str) -> str | None:
    """O caminho com os segmentos aparados, ou `None` quando ele não tem ao menos dois segmentos
    não vazios de 1 a `MAX_SEGMENT_LENGTH` caracteres."""
    segments = [_SPACES.sub(" ", segment).strip() for segment in path.split("/")]
    if len(segments) < MIN_SEGMENTS:
        return None
    if any(not 0 < len(segment) <= MAX_SEGMENT_LENGTH for segment in segments):
        return None
    return "/".join(segments)


def tag_index(known_paths: Iterable[str]) -> dict[str, str]:
    """Os caminhos conhecidos pela chave normalizada; na colisão vale o primeiro."""
    index: dict[str, str] = {}
    for path in known_paths:
        index.setdefault(normalize_tag_path(path), path)
    return index


def find_tag(path: str, known_paths: Iterable[str]) -> str | None:
    """O caminho de `known_paths` que coincide com `path` na comparação normalizada."""
    return tag_index(known_paths).get(normalize_tag_path(path))
