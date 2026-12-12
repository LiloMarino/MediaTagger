"""O mosaico de um evento: até 9 miniaturas numa grade 3 por 3, num só JPEG para o modelo."""

import io
from collections.abc import Sequence
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from ..media import JPEG_QUALITY

MOSAIC_COLUMNS = 3
MAX_CELLS = MOSAIC_COLUMNS * MOSAIC_COLUMNS
# Um cinza neutro: não puxa a leitura do modelo para nenhuma cor.
BACKGROUND = (128, 128, 128)


def spread_indexes(count: int, cells: int = MAX_CELLS) -> list[int]:
    """Os índices das miniaturas que entram no mosaico, espalhados por igual do primeiro ao
    último; com `cells` ou menos miniaturas, todas entram."""
    if count <= cells:
        return list(range(count))
    last = cells - 1
    return list(dict.fromkeys(round(cell * (count - 1) / last) for cell in range(cells)))


def _open_thumbnail(path: Path) -> Image.Image | None:
    try:
        with Image.open(path) as thumbnail:
            return thumbnail.convert("RGB")
    except (OSError, UnidentifiedImageError):
        return None


def build_mosaic(thumbnails: Sequence[Path], cell: int) -> bytes | None:
    """O JPEG do mosaico das miniaturas (em ordem de tempo), cada uma cabendo na célula de `cell`
    pixels com o aspecto que tem. Miniatura que não existe ou não abre fica de fora; sem nenhuma
    que sirva, `None`."""
    existing = [path for path in thumbnails if path.is_file()]
    opened = (_open_thumbnail(existing[index]) for index in spread_indexes(len(existing)))
    chosen = [image for image in opened if image is not None]
    if not chosen:
        return None

    columns = min(MOSAIC_COLUMNS, len(chosen))
    rows = -(-len(chosen) // columns)
    canvas = Image.new("RGB", (columns * cell, rows * cell), BACKGROUND)
    for position, image in enumerate(chosen):
        image.thumbnail((cell, cell), Image.Resampling.LANCZOS)
        left = (position % columns) * cell + (cell - image.width) // 2
        top = (position // columns) * cell + (cell - image.height) // 2
        canvas.paste(image, (left, top))
    buffer = io.BytesIO()
    canvas.save(buffer, format="JPEG", quality=JPEG_QUALITY)
    return buffer.getvalue()
