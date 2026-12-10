import io
from pathlib import Path

import pytest
from PIL import Image

from helpers import image_bytes
from mediatagger.media import MediaError, jpeg_data_url, prepare_image


def decoded(jpeg: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(jpeg))
    image.load()
    return image


def test_orientation_6_swaps_width_and_height() -> None:
    source = io.BytesIO(image_bytes((80, 40), orientation=6))

    result = decoded(prepare_image(source, 768))

    assert result.size == (40, 80)


def test_the_larger_side_is_reduced_to_max_side_keeping_the_ratio() -> None:
    result = decoded(prepare_image(io.BytesIO(image_bytes((3000, 2000))), 768))
    assert result.size == (768, 512)


def test_the_reduction_is_measured_after_the_orientation() -> None:
    result = decoded(prepare_image(io.BytesIO(image_bytes((3000, 2000), orientation=6)), 768))
    assert result.size == (512, 768)


def test_a_small_image_is_not_enlarged() -> None:
    result = decoded(prepare_image(io.BytesIO(image_bytes((200, 100))), 768))
    assert result.size == (200, 100)


def test_the_output_is_an_rgb_jpeg() -> None:
    png = io.BytesIO()
    Image.new("RGBA", (30, 30), (0, 0, 0, 0)).save(png, format="PNG")
    png.seek(0)

    result = decoded(prepare_image(png, 768))

    assert result.format == "JPEG"
    assert result.mode == "RGB"


def test_heic_opens_and_is_reduced() -> None:
    try:
        heic = image_bytes((1600, 800), fmt="HEIF")
    except (KeyError, ValueError, OSError) as error:
        pytest.skip(f"o pillow-heif não gravou um HEIC neste ambiente: {error}")

    result = decoded(prepare_image(io.BytesIO(heic), 768))

    assert result.format == "JPEG"
    assert result.size == (768, 384)


def test_a_path_is_read_and_left_untouched(tmp_path: Path) -> None:
    original = image_bytes((120, 60), orientation=6)
    path = tmp_path / "foto.jpg"
    path.write_bytes(original)
    modified = path.stat().st_mtime_ns

    prepare_image(path, 64)

    assert path.read_bytes() == original
    assert path.stat().st_mtime_ns == modified


def test_a_file_that_is_not_an_image_raises_media_error() -> None:
    with pytest.raises(MediaError):
        prepare_image(io.BytesIO(b"isto nao e uma imagem"), 768)


def test_jpeg_data_url_prefix_and_payload() -> None:
    assert jpeg_data_url(b"abc") == "data:image/jpeg;base64,YWJj"
