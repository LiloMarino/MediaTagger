import json
import shutil
from pathlib import Path

import pytest

from helpers import image_bytes
from mediatagger.xmp import (
    ExifTool,
    ExifToolMissingError,
    XmpError,
    append_tags,
    create_sidecar,
    merge_acdsee_categories,
    read_sidecars,
    tag_arguments,
)

requires_exiftool = pytest.mark.skipif(shutil.which("exiftool") is None, reason="sem exiftool")

ACDSEE = "XMP-acdsee:Categories"


def test_each_tag_goes_to_the_five_list_fields_with_its_own_notation() -> None:
    arguments = tag_arguments(["Evento/Aniversário"])

    assert arguments == [
        "-XMP-digiKam:TagsList-=Evento/Aniversário",
        "-XMP-digiKam:TagsList+=Evento/Aniversário",
        "-XMP-lr:HierarchicalSubject-=Evento|Aniversário",
        "-XMP-lr:HierarchicalSubject+=Evento|Aniversário",
        "-XMP-mediapro:CatalogSets-=Evento|Aniversário",
        "-XMP-mediapro:CatalogSets+=Evento|Aniversário",
        "-XMP-microsoft:LastKeywordXMP-=Evento/Aniversário",
        "-XMP-microsoft:LastKeywordXMP+=Evento/Aniversário",
        "-XMP-dc:Subject-=Aniversário",
        "-XMP-dc:Subject+=Aniversário",
    ]


def test_categories_are_built_with_only_the_leaf_assigned() -> None:
    assert merge_acdsee_categories(None, ["A/B"]) == (
        '<Categories><Category Assigned="0">A<Category Assigned="1">B</Category></Category>'
        "</Categories>"
    )


def test_categories_join_equal_branches_and_keep_an_assigned_leaf() -> None:
    existing = (
        '<Categories><Category Assigned="1">A<Category Assigned="1">X</Category></Category>'
        "</Categories>"
    )

    merged = merge_acdsee_categories(existing, ["A/B", "A/X", "C"])

    assert merged == (
        '<Categories><Category Assigned="1">A<Category Assigned="1">X</Category>'
        '<Category Assigned="1">B</Category></Category><Category Assigned="1">C</Category>'
        "</Categories>"
    )


def test_categories_escape_the_names() -> None:
    merged = merge_acdsee_categories(None, ["Pai & Filho/<Avô>"])

    assert "Pai &amp; Filho" in merged
    assert "&lt;Avô&gt;" in merged
    assert merge_acdsee_categories(merged, ["Pai & Filho/<Avô>"]) == merged


def test_categories_that_cannot_be_read_are_not_overwritten() -> None:
    with pytest.raises(XmpError):
        merge_acdsee_categories("<Categories><Category>", ["A"])


def test_exiftool_without_the_program_says_how_to_install_it() -> None:
    tool = ExifTool(locate=lambda: None)

    with pytest.raises(ExifToolMissingError, match="Diagnóstico"):
        tool.run(["-ver"])


@requires_exiftool
def test_one_exiftool_process_answers_many_commands_and_reads_accents(tmp_path: Path) -> None:
    folder = tmp_path / "Fotos ç"
    folder.mkdir()
    media = folder / "aniversário.jpg"
    media.write_bytes(image_bytes())
    sidecar = Path(f"{media}.xmp")
    tool = ExifTool()
    try:
        version = tool.run(["-ver"]).stdout.strip()
        create_sidecar(tool, str(media), str(sidecar))
        append_tags(tool, str(sidecar), ["Evento/Aniversário"])
        append_tags(tool, str(sidecar), ["Evento/Aniversário"])
        content = read_sidecars(tool, [str(sidecar)])
    finally:
        tool.close()

    assert version[0].isdigit()
    (found,) = content.values()
    assert found.tags == ("Evento/Aniversário",)
    assert found.categories is not None
    assert "Aniversário" in found.categories


@requires_exiftool
def test_a_sidecar_born_from_media_without_embedded_xmp_is_valid(tmp_path: Path) -> None:
    media = tmp_path / "a.jpg"
    media.write_bytes(image_bytes())
    sidecar = tmp_path / "a.jpg.xmp"
    tool = ExifTool()
    try:
        create_sidecar(tool, str(media), str(sidecar))
        listing = json.loads(tool.run(["-j", "-XMP:all", str(sidecar)]).stdout)
    finally:
        tool.close()

    assert sidecar.read_text(encoding="utf-8").lstrip().startswith("<?xpacket")
    assert listing[0]["SourceFile"].endswith("a.jpg.xmp")


@requires_exiftool
def test_a_sidecar_born_from_media_with_embedded_xmp_inherits_it(tmp_path: Path) -> None:
    media = tmp_path / "a.jpg"
    media.write_bytes(image_bytes())
    sidecar = tmp_path / "a.jpg.xmp"
    tool = ExifTool()
    try:
        tool.run(["-overwrite_original", "-XMP-xmp:Rating=3", "-XMP-dc:Title=Praia", str(media)])
        create_sidecar(tool, str(media), str(sidecar))
        listing = json.loads(
            tool.run(["-j", "-XMP-xmp:Rating", "-XMP-dc:Title", str(sidecar)]).stdout
        )
    finally:
        tool.close()

    assert listing[0]["Rating"] == 3
    assert listing[0]["Title"] == "Praia"


@requires_exiftool
def test_a_sidecar_that_exists_is_never_replaced_by_a_new_one(tmp_path: Path) -> None:
    media = tmp_path / "a.jpg"
    media.write_bytes(image_bytes())
    sidecar = tmp_path / "a.jpg.xmp"
    sidecar.write_text("conteúdo do usuário", encoding="utf-8")
    tool = ExifTool()
    try:
        with pytest.raises(XmpError):
            create_sidecar(tool, str(media), str(sidecar))
    finally:
        tool.close()

    assert sidecar.read_text(encoding="utf-8") == "conteúdo do usuário"
