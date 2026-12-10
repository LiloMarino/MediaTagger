"""Constantes e montadores de dados sintéticos dos testes."""

import io
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from PIL import ExifTags, Image

PORT = 8765
BASE_URL = f"http://127.0.0.1:{PORT}"
ORIGIN = {"Origin": BASE_URL}


DIGIKAM_SCHEMA = """
CREATE TABLE AlbumRoots (id INTEGER PRIMARY KEY, label TEXT, status INTEGER NOT NULL,
    type INTEGER NOT NULL, identifier TEXT, specificPath TEXT, caseSensitivity INTEGER,
    UNIQUE(identifier, specificPath));
CREATE TABLE Albums (id INTEGER PRIMARY KEY, albumRoot INTEGER NOT NULL,
    relativePath TEXT NOT NULL, date DATE, caption TEXT, collection TEXT, icon INTEGER,
    modificationDate DATETIME, UNIQUE(albumRoot, relativePath));
CREATE TABLE Images (id INTEGER PRIMARY KEY, album INTEGER, name TEXT NOT NULL,
    status INTEGER NOT NULL, category INTEGER NOT NULL, modificationDate DATETIME,
    fileSize INTEGER, uniqueHash TEXT, manualOrder INTEGER, UNIQUE (album, name));
CREATE TABLE Tags (id INTEGER PRIMARY KEY, pid INTEGER, name TEXT NOT NULL, icon INTEGER,
    iconkde TEXT, UNIQUE (name, pid));
CREATE TABLE ImageTags (imageid INTEGER NOT NULL, tagid INTEGER NOT NULL,
    UNIQUE (imageid, tagid));
CREATE TABLE TagProperties (tagid INTEGER, property TEXT, value TEXT);
CREATE TABLE Settings (keyword TEXT NOT NULL UNIQUE, value TEXT);
"""


def create_digikam_db(path: Path, *, version: str | None = "16", wal: bool = False) -> Path:
    """Um banco do digiKam mínimo, com o esquema das tabelas que o app lê e a DBVersion."""
    connection = sqlite3.connect(path)
    if wal:
        connection.execute("PRAGMA journal_mode=WAL")
    connection.executescript(DIGIKAM_SCHEMA)
    if version is not None:
        connection.execute("INSERT INTO Settings VALUES ('DBVersion', ?)", (version,))
    connection.commit()
    connection.close()
    return path


@contextmanager
def digikam_connection(path: Path) -> Iterator[sqlite3.Connection]:
    """Abre o banco sintético para escrita e grava ao sair."""
    with closing(sqlite3.connect(path)) as connection:
        yield connection
        connection.commit()


def add_tag(
    connection: sqlite3.Connection, tag_id: int, pid: int, name: str, *properties: str
) -> None:
    connection.execute("INSERT INTO Tags (id, pid, name) VALUES (?, ?, ?)", (tag_id, pid, name))
    connection.executemany(
        "INSERT INTO TagProperties (tagid, property) VALUES (?, ?)",
        [(tag_id, prop) for prop in properties],
    )


def add_root(connection: sqlite3.Connection, root_id: int, identifier: str, path: str) -> None:
    connection.execute(
        "INSERT INTO AlbumRoots (id, status, type, identifier, specificPath) "
        "VALUES (?, 0, 1, ?, ?)",
        (root_id, identifier, path),
    )


def add_album(connection: sqlite3.Connection, album_id: int, root_id: int, relative: str) -> None:
    connection.execute(
        "INSERT INTO Albums (id, albumRoot, relativePath) VALUES (?, ?, ?)",
        (album_id, root_id, relative),
    )


def add_image(
    connection: sqlite3.Connection,
    image_id: int,
    album_id: int,
    name: str,
    *tag_ids: int,
    status: int = 1,
    category: int = 1,
) -> None:
    connection.execute(
        "INSERT INTO Images (id, album, name, status, category) VALUES (?, ?, ?, ?, ?)",
        (image_id, album_id, name, status, category),
    )
    connection.executemany(
        "INSERT INTO ImageTags (imageid, tagid) VALUES (?, ?)",
        [(image_id, tag_id) for tag_id in tag_ids],
    )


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


def image_bytes(
    size: tuple[int, int] = (64, 48),
    *,
    fmt: str = "JPEG",
    orientation: int | None = None,
    taken: str | None = None,
) -> bytes:
    """Uma imagem sintética codificada em `fmt`, com a orientação e o `DateTimeOriginal`
    ("2024:01:31 15:30:00") do EXIF quando pedidos."""
    image = Image.new("RGB", size, (200, 40, 40))
    exif = Image.Exif()
    if orientation is not None:
        exif[0x0112] = orientation
    if taken is not None:
        exif.get_ifd(ExifTags.IFD.Exif)[ExifTags.Base.DateTimeOriginal] = taken
    buffer = io.BytesIO()
    image.save(buffer, format=fmt, exif=exif)
    return buffer.getvalue()
