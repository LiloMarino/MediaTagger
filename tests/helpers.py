"""Constantes e montadores de dados sintéticos dos testes."""

import sqlite3
from pathlib import Path

PORT = 8765
BASE_URL = f"http://127.0.0.1:{PORT}"
ORIGIN = {"Origin": BASE_URL}


def create_digikam_db(path: Path, *, version: str | None = "13", wal: bool = False) -> Path:
    """Um banco do digiKam mínimo: só a tabela Settings, com a DBVersion."""
    connection = sqlite3.connect(path)
    if wal:
        connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("CREATE TABLE Settings (keyword TEXT NOT NULL UNIQUE, value TEXT)")
    if version is not None:
        connection.execute("INSERT INTO Settings VALUES ('DBVersion', ?)", (version,))
    connection.commit()
    connection.close()
    return path


def write_digikamrc(
    local_appdata: Path,
    *,
    db_type: str = "QSQLITE",
    db_folder: str = "C:/Fotos/Banco/",
    xmp_reading: str | None = "true",
    compatible_name: str | None = "false",
    writing_mode: str | None = "1",
) -> Path:
    """Um digikamrc sintético, com grupos aninhados como os do KConfig."""
    metadata = ["[Metadata Settings]"]
    if xmp_reading is not None:
        metadata.append(f"Use XMP Sidecar For Reading={xmp_reading}")
    if compatible_name is not None:
        metadata.append(f"Use Compatible File Name={compatible_name}")
    if writing_mode is not None:
        metadata.append(f"Metadata Writing Mode={writing_mode}")
    lines = [
        "[Album Settings]",
        "Album Category=Pessoas, Eventos",
        "",
        "[Database Settings]",
        f"Database Type={db_type}",
        f"Database Name={db_folder}",
        "",
        *metadata,
        "",
        "[DMetadata Settings][readTagsNamespaces][#0000]",
        "Namespace Name=Xmp.digiKam.TagsList",
    ]
    path = local_appdata / "digikamrc"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
