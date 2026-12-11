from datetime import datetime

import pytest

from mediatagger.inventory.dates import (
    date_from_exif,
    date_from_filename,
    date_from_mtime,
    has_reliable_time,
    resolve_date,
)

NOON = datetime(2024, 1, 31, 15, 30, 0)


@pytest.mark.parametrize(
    "name",
    [
        "IMG_20240131_153000.jpg",
        "VID_20240131_153000.mp4",
        "20240131_153000.jpg",
        "PXL_20240131_153000123.jpg",
        "Screenshot_20240131-153000.png",
        "pasta_IMG_20240131_153000_final.jpeg",
    ],
)
def test_the_phone_camera_name_patterns_give_the_date_and_time(name: str) -> None:
    assert date_from_filename(name) == NOON


def test_the_whatsapp_name_gives_only_the_date() -> None:
    assert date_from_filename("IMG-20240131-WA0001.jpg") == datetime(2024, 1, 31)


@pytest.mark.parametrize("name", ["foto.jpg", "IMG_1234.jpg", "IMG_20241341_153000.jpg"])
def test_a_name_without_a_valid_date_gives_none(name: str) -> None:
    assert date_from_filename(name) is None


def test_the_exif_text_is_read_and_a_zeroed_or_odd_one_is_not() -> None:
    assert date_from_exif("2024:01:31 15:30:00") == NOON
    assert date_from_exif("0000:00:00 00:00:00") is None
    assert date_from_exif("ontem") is None
    assert date_from_exif(None) is None


def test_the_sources_are_tried_in_the_order_exif_filename_mtime() -> None:
    mtime_ns = 1_700_000_000 * 1_000_000_000
    exif = datetime(2020, 5, 17, 8, 0, 0)

    assert resolve_date("IMG_20240131_153000.jpg", mtime_ns, exif).source == "exif"
    assert resolve_date("IMG_20240131_153000.jpg", mtime_ns, exif).value == exif
    named = resolve_date("IMG_20240131_153000.jpg", mtime_ns, None)
    assert (named.source, named.value) == ("filename", NOON)
    modified = resolve_date("foto.jpg", mtime_ns, None)
    assert (modified.source, modified.value) == ("mtime", date_from_mtime(mtime_ns))


@pytest.mark.parametrize(
    ("name", "source", "expected"),
    [
        ("foto.jpg", "exif", True),
        ("IMG_20240131_153000.jpg", "filename", True),
        ("IMG-20240131-WA0001.jpg", "filename", False),
        ("IMG_20241341_153000-WA0001.jpg", "filename", False),
        ("foto.jpg", "mtime", False),
        ("IMG_20240131_153000.jpg", "mtime", False),
        ("foto.jpg", None, False),
    ],
)
def test_only_the_exif_and_a_name_with_date_and_time_give_a_reliable_time_of_day(
    name: str, source: str | None, expected: bool
) -> None:
    assert has_reliable_time(name, source) is expected
