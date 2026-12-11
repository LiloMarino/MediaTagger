import io
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from helpers import encode, scene
from mediatagger.inventory import similarity
from mediatagger.inventory.photo import make_thumbnail
from mediatagger.inventory.similarity import (
    ThumbnailComparer,
    block_difference,
    load_thumbnail,
    thumbnails_match,
)


def thumbnail_of(tmp_path: Path, name: str, image: Image.Image) -> Path:
    """Grava a miniatura de 320 px que o inventário geraria para a imagem."""
    path = tmp_path / f"{name}.webp"
    path.write_bytes(make_thumbnail(image))
    return path


def reopened(content: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(content))
    image.load()
    return image


def matches(first: Path, second: Path) -> bool:
    return thumbnails_match(load_thumbnail(first), load_thumbnail(second))


def card(text: str) -> Image.Image:
    """Um cartão branco com um número grande, como um comprovante."""
    image = Image.new("RGB", (1600, 1000), "white")
    ImageDraw.Draw(image).text(
        (100, 300), text, fill="black", font=ImageFont.load_default(size=260)
    )
    return image


# --- as cópias passam -----------------------------------------------------------------------


def test_a_recompressed_copy_passes(tmp_path: Path) -> None:
    base = scene(1)
    original = thumbnail_of(tmp_path, "original", base)
    copy = thumbnail_of(tmp_path, "copia", reopened(encode(base, quality=60)))

    assert matches(original, copy)


def test_a_copy_reduced_to_half_passes(tmp_path: Path) -> None:
    base = scene(2)
    original = thumbnail_of(tmp_path, "original", base)
    copy = thumbnail_of(tmp_path, "copia", base.resize((base.width // 2, base.height // 2)))

    assert matches(original, copy)


def test_a_messaging_app_copy_passes(tmp_path: Path) -> None:
    base = scene(3)
    shrunk = base.resize((1600, 1200), Image.Resampling.LANCZOS)
    original = thumbnail_of(tmp_path, "original", base)
    copy = thumbnail_of(tmp_path, "copia", reopened(encode(shrunk, quality=70)))

    assert matches(original, copy)


# --- o que não é cópia não passa ------------------------------------------------------------


@pytest.mark.parametrize("seed", [1, 2, 9])
def test_a_burst_shot_does_not_pass(tmp_path: Path, seed: int) -> None:
    first = thumbnail_of(tmp_path, "primeira", scene(seed))
    second = thumbnail_of(tmp_path, "segunda", scene(seed, shift=(0.03, 0.02), take=1))

    assert not matches(first, second)


def test_the_same_layout_with_another_number_does_not_pass(tmp_path: Path) -> None:
    first = thumbnail_of(tmp_path, "um", card("R$ 1.250"))
    second = thumbnail_of(tmp_path, "dois", card("R$ 9.870"))

    assert not matches(first, second)


def test_a_different_aspect_does_not_pass_even_with_the_same_content(tmp_path: Path) -> None:
    base = scene(4, (2000, 1500))
    cropped = base.crop((0, 0, 2000, 1440))
    first = thumbnail_of(tmp_path, "inteira", base)
    second = thumbnail_of(tmp_path, "cortada", cropped)

    assert block_difference(load_thumbnail(first), load_thumbnail(second)) is None
    assert not matches(first, second)


def test_the_aspect_tolerance_is_two_percent(tmp_path: Path) -> None:
    base = scene(5, (2000, 1500))
    first = load_thumbnail(thumbnail_of(tmp_path, "a", base))
    within = load_thumbnail(thumbnail_of(tmp_path, "b", base.resize((2000, 1480))))
    beyond = load_thumbnail(thumbnail_of(tmp_path, "c", base.resize((2000, 1440))))

    assert block_difference(first, within) is not None
    assert block_difference(first, beyond) is None


# --- o comparador ---------------------------------------------------------------------------


def test_the_comparer_confirms_a_pair_and_rejects_a_missing_or_unreadable_thumbnail(
    tmp_path: Path,
) -> None:
    base = scene(6)
    original = thumbnail_of(tmp_path, "original", base)
    copy = thumbnail_of(tmp_path, "copia", reopened(encode(base, quality=60)))
    broken = tmp_path / "quebrada.webp"
    broken.write_bytes(b"isto nao e uma imagem")
    comparer = ThumbnailComparer()

    assert comparer.confirms(original, copy)
    assert not comparer.confirms(original, None)
    assert not comparer.confirms(None, copy)
    assert not comparer.confirms(original, tmp_path / "nao_existe.webp")
    assert not comparer.confirms(original, broken)


def test_the_comparer_opens_each_thumbnail_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = scene(7)
    first = thumbnail_of(tmp_path, "a", base)
    second = thumbnail_of(tmp_path, "b", reopened(encode(base, quality=60)))
    opened: list[Path] = []
    original = similarity.load_thumbnail

    def counting(path: Path) -> similarity.ThumbnailPixels:
        opened.append(path)
        return original(path)

    monkeypatch.setattr(similarity, "load_thumbnail", counting)
    comparer = ThumbnailComparer()

    comparer.confirms(first, second)
    comparer.confirms(second, first)

    assert sorted(opened) == [first, second]
