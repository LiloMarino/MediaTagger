from helpers import write_digikamrc
from mediatagger.digikamrc import parse_digikamrc, read_database_file, read_digikam_settings

SAMPLE = """\
# comentário
[Database Settings]
Database Type=QSQLITE
Database Name=C:/Fotos/Banco/

[Metadata Settings]
Use XMP Sidecar For Reading=true
Metadata Writing Mode=1

[DMetadata Settings][readTagsNamespaces][#0000]
Namespace Name=Xmp.digiKam.TagsList
Separator=/

[DMetadata Settings][readTagsNamespaces][#0001]
Namespace Name=Xmp.lr.hierarchicalSubject
"""


def test_parse_handles_nested_groups_and_keys_with_spaces() -> None:
    groups = parse_digikamrc(SAMPLE)

    assert groups[("Database Settings",)]["Database Name"] == "C:/Fotos/Banco/"
    assert groups[("Metadata Settings",)]["Use XMP Sidecar For Reading"] == "true"
    nested = groups[("DMetadata Settings", "readTagsNamespaces", "#0000")]
    assert nested == {"Namespace Name": "Xmp.digiKam.TagsList", "Separator": "/"}
    assert groups[("DMetadata Settings", "readTagsNamespaces", "#0001")]["Namespace Name"] == (
        "Xmp.lr.hierarchicalSubject"
    )


def test_value_keeps_equals_signs_after_the_first() -> None:
    groups = parse_digikamrc("[G]\nChave=a=b\n")
    assert groups[("G",)]["Chave"] == "a=b"


def test_settings_and_database_file(app_dirs) -> None:
    write_digikamrc(app_dirs / "localappdata", db_folder="C:/Fotos/Banco/")

    settings = read_digikam_settings()

    assert settings is not None
    assert settings.use_xmp_sidecar_for_reading == "true"
    assert settings.use_compatible_file_name == "false"
    assert settings.metadata_writing_mode == "1"
    assert read_database_file() == "C:/Fotos/Banco/digikam4.db"


def test_other_database_type_has_no_database_file(app_dirs) -> None:
    write_digikamrc(app_dirs / "localappdata", db_type="QMYSQL")
    assert read_database_file() == ""


def test_missing_file_gives_none() -> None:
    assert read_digikam_settings() is None
    assert read_database_file() == ""
