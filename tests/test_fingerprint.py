import hashlib
import io
import shutil
import subprocess
from itertools import combinations
from pathlib import Path

import imagehash
import pytest
from PIL import Image

from backend import tools
from backend.config import DEFAULT_PHASH_LIMIT
from backend.inventory import fingerprint
from backend.inventory.fingerprint import fingerprint_file, fingerprint_image
from backend.inventory.photo import decode_photo
from backend.media import MediaError
from helpers import encode, scene

SEEDS = range(1, 7)
# Os 80% do lado maior de uma foto de PHOTO_SIZE, a proporção em que o WhatsApp reduz.
WHATSAPP_SIDE = 800


def reopen(content: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(content))
    image.load()
    return image


def shrink(image: Image.Image, side: int) -> Image.Image:
    factor = side / max(image.size)
    size = (round(image.width * factor), round(image.height * factor))
    return image.resize(size, Image.Resampling.LANCZOS)


def distance(a: Image.Image, b: Image.Image) -> int:
    return int(imagehash.phash(a) - imagehash.phash(b))


def write_photo(folder: Path, name: str, content: bytes) -> Path:
    path = folder / name
    path.write_bytes(content)
    return path


# --- o hash de conteúdo da foto -------------------------------------------------------------


def test_the_same_pixels_with_different_metadata_have_the_same_content_hash(tmp_path: Path) -> None:
    base = scene(1, (400, 300))
    plain = write_photo(tmp_path, "a.jpg", encode(base, quality=90))
    tagged = write_photo(tmp_path, "b.jpg", encode(base, quality=90, exif=exif_with_date()))

    assert plain.read_bytes() != tagged.read_bytes()
    assert (
        hashlib.sha256(plain.read_bytes()).hexdigest()
        != hashlib.sha256(tagged.read_bytes()).hexdigest()
    )
    assert fingerprint_file(plain, "photo") == fingerprint_file(tagged, "photo")


def exif_with_date() -> Image.Exif:
    exif = Image.Exif()
    exif.get_ifd(0x8769)[0x9003] = "2024:01:31 15:30:00"
    exif[0x010F] = "Outra câmera"
    return exif


def test_the_exif_orientation_is_applied_before_the_hash(tmp_path: Path) -> None:
    base = scene(2, (300, 200))
    upright = write_photo(tmp_path, "a.png", encode(base, "PNG"))
    # A orientação 6 manda girar 90 graus no sentido horário ao exibir: o arquivo guarda a foto
    # deitada, e o EXIF a levanta.
    sideways = Image.Exif()
    sideways[0x0112] = 6
    stored = base.transpose(Image.Transpose.ROTATE_90)
    rotated = write_photo(tmp_path, "b.png", encode(stored, "PNG", exif=sideways))

    assert decode_photo(rotated).image.size == base.size
    assert fingerprint_file(upright, "photo") == fingerprint_file(rotated, "photo")


def test_a_heic_with_other_metadata_has_the_same_content_hash(tmp_path: Path) -> None:
    base = scene(3, (400, 300))
    try:
        first = encode(base, "HEIF", quality=80)
        second = encode(base, "HEIF", quality=80, exif=exif_with_date())
    except (KeyError, ValueError, OSError) as error:
        pytest.skip(f"o pillow-heif não gravou um HEIC neste ambiente: {error}")
    a = write_photo(tmp_path, "a.heic", first)
    b = write_photo(tmp_path, "b.heic", second)

    assert first != second
    assert fingerprint_file(a, "photo") == fingerprint_file(b, "photo")


def test_the_hash_covers_mode_and_size_along_with_the_bytes() -> None:
    gray = Image.new("L", (4, 4), 7)
    rgb = Image.new("RGB", (4, 4), (7, 7, 7))
    wide = Image.new("L", (2, 8), 7)

    hashes = {
        fingerprint_image(gray).content_hash,
        fingerprint_image(rgb).content_hash,
        fingerprint_image(wide).content_hash,
    }

    assert len(hashes) == 3


def test_a_palette_image_hash_follows_its_colors() -> None:
    first = Image.new("P", (4, 4), 0)
    first.putpalette([255, 0, 0] * 256)
    second = Image.new("P", (4, 4), 0)
    second.putpalette([0, 255, 0] * 256)

    assert fingerprint_image(first).content_hash != fingerprint_image(second).content_hash


def test_the_fingerprint_has_the_phash_and_the_oriented_size(tmp_path: Path) -> None:
    sideways = Image.Exif()
    sideways[0x0112] = 6
    path = write_photo(tmp_path, "a.jpg", encode(scene(4, (300, 200)), exif=sideways))

    result = fingerprint_file(path, "photo")

    assert (result.width, result.height) == (200, 300)
    assert result.phash is not None
    assert len(result.phash) == 16
    int(result.phash, 16)


def test_a_file_that_is_not_an_image_raises_media_error(tmp_path: Path) -> None:
    path = write_photo(tmp_path, "quebrada.jpg", b"isto nao e uma imagem")

    with pytest.raises(MediaError):
        fingerprint_file(path, "photo")


# --- o hash de conteúdo do vídeo ------------------------------------------------------------


def make_video(path: Path, *extra: str) -> Path:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        pytest.skip("o ffmpeg não está no PATH")
    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=160x120:rate=10:duration=1",
            "-c:v",
            "mpeg4",
            *extra,
            "-y",
            str(path),
        ],
        check=True,
    )
    return path


def test_a_remuxed_video_with_other_metadata_has_the_same_content_hash(tmp_path: Path) -> None:
    original = make_video(tmp_path / "a.mp4")
    remuxed = tmp_path / "b.mp4"
    subprocess.run(
        [
            str(shutil.which("ffmpeg")),
            "-v",
            "error",
            "-i",
            str(original),
            "-c",
            "copy",
            "-metadata",
            "title=Outro título",
            "-y",
            str(remuxed),
        ],
        check=True,
    )

    assert original.read_bytes() != remuxed.read_bytes()
    assert fingerprint_file(original, "video") == fingerprint_file(remuxed, "video")
    assert fingerprint_file(original, "video").phash is None


def test_different_videos_have_different_content_hashes(tmp_path: Path) -> None:
    first = make_video(tmp_path / "a.mp4")
    second = make_video(tmp_path / "b.mp4", "-t", "0.5")

    assert fingerprint_file(first, "video") != fingerprint_file(second, "video")


def test_a_video_that_ffmpeg_cannot_read_raises_media_error(tmp_path: Path) -> None:
    if shutil.which("ffmpeg") is None:
        pytest.skip("o ffmpeg não está no PATH")
    path = write_photo(tmp_path, "falso.mp4", b"video")

    with pytest.raises(MediaError, match="FFmpeg"):
        fingerprint_file(path, "video")


def test_without_ffmpeg_the_video_reports_where_to_install_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tools.shutil, "which", lambda name: None)
    path = write_photo(tmp_path, "filme.mp4", b"video")

    with pytest.raises(MediaError) as error:
        fingerprint_file(path, "video")

    assert str(error.value) == fingerprint.FFMPEG_MISSING_REASON
    assert "Diagnóstico" in str(error.value)


# --- a calibração do limite do pHash --------------------------------------------------------


def test_the_default_phash_limit_separates_the_same_photo_from_different_ones() -> None:
    same: list[int] = []
    different: list[int] = []
    bursts: list[int] = []
    scenes = {seed: scene(seed) for seed in SEEDS}
    for seed, base in scenes.items():
        # Recompressão (qualidade 95 e 60), a redução do WhatsApp (80% do lado maior, qualidade
        # 75) e a redução a 50%.
        same.append(distance(base, reopen(encode(base, quality=95))))
        same.append(distance(base, reopen(encode(base, quality=60))))
        same.append(distance(base, reopen(encode(shrink(base, WHATSAPP_SIDE), quality=75))))
        same.append(distance(base, shrink(base, base.width // 2)))
        # A rajada: a mesma cena deslocada em 3% e com o brilho um pouco diferente.
        shifted = scene(seed, shift=(0.03, 0.02), brightness=1.04, take=1)
        bursts.append(distance(base, shifted))
    for first, second in combinations(SEEDS, 2):
        different.append(distance(scenes[first], scenes[second]))

    assert max(same) <= DEFAULT_PHASH_LIMIT
    assert min(different) > DEFAULT_PHASH_LIMIT
    # Duas fotos seguidas da mesma cena não são a mesma foto.
    assert min(bursts) > DEFAULT_PHASH_LIMIT
