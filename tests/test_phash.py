import numpy as np
import pytest
from PIL import Image, ImageDraw

from backend.inventory.phash import phash


def gradient() -> Image.Image:
    x = np.linspace(0, 255, 120)[None, :].repeat(80, 0)
    y = np.linspace(0, 255, 80)[:, None].repeat(120, 1)
    return Image.fromarray(((x + 2 * y) / 3).astype(np.uint8))


def noise() -> Image.Image:
    return Image.fromarray(np.random.default_rng(42).integers(0, 256, (90, 140, 3), dtype=np.uint8))


def shapes() -> Image.Image:
    image = Image.new("RGB", (200, 150), (30, 60, 120))
    draw = ImageDraw.Draw(image)
    draw.ellipse((20, 20, 120, 110), fill=(220, 40, 40))
    draw.rectangle((100, 60, 180, 140), fill=(240, 220, 20))
    return image


def flat() -> Image.Image:
    return Image.new("RGB", (64, 48), (90, 140, 200))


def horizontal_ramp() -> Image.Image:
    return Image.fromarray(np.tile(np.linspace(0, 255, 256).astype(np.uint8), (64, 1)))


def tiny() -> Image.Image:
    return Image.fromarray(np.random.default_rng(7).integers(0, 256, (9, 13), dtype=np.uint8))


# Os valores são os que o `imagehash.phash` dava para estas imagens: os pHashes gravados antes da
# troca de implementação continuam valendo.
PINNED = [
    (gradient, "aa2abf0aea02ee00"),
    (noise, "fc0941859bfd33e0"),
    (shapes, "956e6e95b1916a91"),
    (flat, "8000000000000000"),
    (horizontal_ramp, "aa00000000000000"),
    (tiny, "e3a3f44b839aa368"),
    (lambda: noise().convert("RGBA"), "fc0941859bfd33e0"),
    (lambda: shapes().convert("P", palette=Image.Palette.ADAPTIVE), "956e6e95b1916a91"),
]


@pytest.mark.parametrize(("make", "expected"), PINNED)
def test_the_phash_keeps_the_value_the_imagehash_library_gave(make, expected: str) -> None:
    assert phash(make()) == expected


def test_the_phash_is_16_hex_characters() -> None:
    value = phash(noise())

    assert len(value) == 16
    int(value, 16)
