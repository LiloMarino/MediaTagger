"""O mosaico numerado de um grupo: as mídias numa grade, cada célula com o número no canto, num só
JPEG para o modelo."""

import io
from collections.abc import Sequence
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps, UnidentifiedImageError

from ..media import JPEG_QUALITY

# Um cinza neutro: não puxa a leitura do modelo para nenhuma cor.
BACKGROUND = (128, 128, 128)
BADGE_BACKGROUND = (0, 0, 0)
BADGE_TEXT = (255, 255, 255)
# O número ocupa esta fração do lado da célula, com o mínimo que ainda se lê.
BADGE_FRACTION = 0.22
MIN_BADGE_FONT = 12
BADGE_PADDING = 3


# A imagem de uma célula: o arquivo de uma foto, os bytes de um quadro de vídeo, ou `None` na que
# não existe.
CellSource = Path | bytes | None


def grid_columns(mosaic_size: int) -> int:
    """As colunas da grade cheia: 4 mídias são 2 por 2, 9 são 3 por 3."""
    return round(mosaic_size**0.5)


def split_evenly(count: int, mosaic_size: int) -> list[range]:
    """Os pedaços consecutivos de `count` posições, cada um com até `mosaic_size`: o grupo vira o
    menor número de mosaicos, com os tamanhos o mais iguais possível, e toda posição cai em
    exatamente um."""
    if count <= 0:
        return []
    parts = -(-count // mosaic_size)
    base, extra = divmod(count, parts)
    chunks: list[range] = []
    start = 0
    for index in range(parts):
        size = base + (1 if index < extra else 0)
        chunks.append(range(start, start + size))
        start += size
    return chunks


def _open_cell_image(origin: CellSource, cell: int) -> Image.Image | None:
    if origin is None:
        return None
    try:
        with Image.open(io.BytesIO(origin) if isinstance(origin, bytes) else origin) as source:
            source.thumbnail((cell, cell), Image.Resampling.LANCZOS)
            return ImageOps.exif_transpose(source).convert("RGB")
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError):
        return None


def _draw_number(draw: ImageDraw.ImageDraw, number: int, left: int, top: int, cell: int) -> None:
    font = ImageFont.load_default(size=max(int(cell * BADGE_FRACTION), MIN_BADGE_FONT))
    text = str(number)
    _, _, right, bottom = draw.textbbox((0, 0), text, font=font)
    draw.rectangle(
        (left, top, left + right + 2 * BADGE_PADDING, top + bottom + 2 * BADGE_PADDING),
        fill=BADGE_BACKGROUND,
    )
    draw.text((left + BADGE_PADDING, top + BADGE_PADDING), text, fill=BADGE_TEXT, font=font)


def build_mosaic(sources: Sequence[CellSource], cell: int, columns: int) -> bytes | None:
    """O JPEG do mosaico: `sources[i]` é a célula de número `i + 1`, em ordem de linha, e cabe na
    célula de `cell` pixels com o aspecto que tem. Imagem que não existe ou não abre deixa a célula
    cinza, com o número. Sem nenhuma que abra, `None`."""
    images = [_open_cell_image(path, cell) for path in sources]
    if not any(image is not None for image in images):
        return None

    columns = max(min(columns, len(images)), 1)
    rows = -(-len(images) // columns)
    canvas = Image.new("RGB", (columns * cell, rows * cell), BACKGROUND)
    draw = ImageDraw.Draw(canvas)
    for position, image in enumerate(images):
        left, top = (position % columns) * cell, (position // columns) * cell
        if image is not None:
            canvas.paste(
                image, (left + (cell - image.width) // 2, top + (cell - image.height) // 2)
            )
        _draw_number(draw, position + 1, left, top, cell)
    buffer = io.BytesIO()
    canvas.save(buffer, format="JPEG", quality=JPEG_QUALITY)
    return buffer.getvalue()
