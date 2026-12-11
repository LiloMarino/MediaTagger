"""A conferência de um par de fotos candidatas a duplicata, feita nas miniaturas: o pHash aponta
quem se parece, e esta métrica confirma pedaço a pedaço."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, UnidentifiedImageError

# O maior pedaço (0 a 255, na média das diferenças de cinza) que um par de cópias pode ter:
# recompressão e redução mudam pouco todos os pedaços, e um número trocado ou um deslocamento
# muda muito um pedaço.
MATCH_LIMIT = 8.0
# A diferença relativa máxima entre as proporções (largura / altura) das duas miniaturas.
ASPECT_TOLERANCE = 0.02
COMPARE_SIDE = 256
GRID = 16


@dataclass(frozen=True)
class ThumbnailPixels:
    """A miniatura pronta para comparar: a proporção e o cinza em 256x256."""

    aspect: float
    gray: np.ndarray


def load_thumbnail(path: Path) -> ThumbnailPixels:
    with Image.open(path) as thumbnail:
        aspect = thumbnail.width / thumbnail.height
        gray = thumbnail.convert("L").resize((COMPARE_SIDE, COMPARE_SIDE), Image.Resampling.BOX)
        return ThumbnailPixels(aspect, np.asarray(gray, dtype=np.uint8))


def block_difference(first: ThumbnailPixels, second: ThumbnailPixels) -> float | None:
    """O maior pedaço da grade 16x16 da diferença entre as duas miniaturas; `None` quando as
    proporções divergem."""
    if abs(first.aspect - second.aspect) / max(first.aspect, second.aspect) > ASPECT_TOLERANCE:
        return None
    diff = np.abs(first.gray.astype(np.float32) - second.gray.astype(np.float32))
    side = COMPARE_SIDE // GRID
    blocks = diff.reshape(GRID, side, GRID, side).mean(axis=(1, 3))
    return float(blocks.max())


def thumbnails_match(first: ThumbnailPixels, second: ThumbnailPixels) -> bool:
    difference = block_difference(first, second)
    return difference is not None and difference <= MATCH_LIMIT


class ThumbnailComparer:
    """Confere pares de miniaturas guardando as já abertas: uma foto que é candidata de várias
    outras abre uma vez só durante a rodada."""

    def __init__(self) -> None:
        self._loaded: dict[Path, ThumbnailPixels | None] = {}

    def _pixels(self, path: Path) -> ThumbnailPixels | None:
        if path not in self._loaded:
            try:
                self._loaded[path] = load_thumbnail(path)
            except (OSError, UnidentifiedImageError, ValueError, Image.DecompressionBombError):
                self._loaded[path] = None
        return self._loaded[path]

    def confirms(self, first: Path | None, second: Path | None) -> bool:
        """Sem miniatura legível em um dos lados, o par não é confirmado."""
        if first is None or second is None:
            return False
        first_pixels, second_pixels = self._pixels(first), self._pixels(second)
        if first_pixels is None or second_pixels is None:
            return False
        return thumbnails_match(first_pixels, second_pixels)
