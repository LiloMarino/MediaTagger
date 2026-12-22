"""Constantes e montadores de dados sintéticos dos testes."""

import io
import json
import random
import shutil
import sqlite3
import subprocess
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pytest
from PIL import ExifTags, Image, ImageDraw, ImageFilter

from backend.inventory.models import DuplicateGroup, DuplicateMember
from backend.jobs import JobContext, JobInfo, JobKind, JobRunner, Prepared, Work
from backend.media import MediaError
from backend.similarity.embedder import EMBEDDING_MODEL, EmbeddingError, ImageEmbedder

PORT = 8765
BASE_URL = f"http://127.0.0.1:{PORT}"
ORIGIN = {"Origin": BASE_URL}


def add_duplicate_mark(
    session: Any,
    *,
    item_id: int,
    original_path: str,
    original_location: str,
    kind: str,
    distance: int,
) -> None:
    """Uma cópia marcada: um grupo de dois, com a referência em `original_path` e a cópia em
    `item_id`."""
    group = DuplicateGroup(key=f"grupo-{item_id}")
    session.add(group)
    session.flush()
    session.add_all(
        [
            DuplicateMember(
                group_id=group.id,
                item_id=None,
                path=original_path,
                location=original_location,
                role="reference",
                kind="exact",
                distance=0,
            ),
            DuplicateMember(
                group_id=group.id,
                item_id=item_id,
                path=f"copia-{item_id}",
                location="inbox",
                role="copy",
                kind=kind,
                distance=distance,
            ),
        ]
    )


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
CREATE TABLE ImageInformation (imageid INTEGER PRIMARY KEY, creationDate DATETIME);
CREATE TABLE TagProperties (tagid INTEGER, property TEXT, value TEXT);
CREATE TABLE Settings (keyword TEXT NOT NULL UNIQUE, value TEXT);
"""


def create_digikam_db(path: Path, *, version: str | None = "16", wal: bool = False) -> Path:
    """Um banco do digiKam mínimo, com o esquema das tabelas que o app lê e a DBVersion."""
    connection = sqlite3.connect(path)
    # O banco sintético vive só durante o teste: sem fsync a cada commit.
    connection.execute("PRAGMA synchronous = OFF")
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
        connection.execute("PRAGMA synchronous = OFF")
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
    taken: str | None = None,
) -> None:
    """Uma imagem do banco sintético; `taken` é a `creationDate` do digiKam
    (`2024-12-24T19:00:00.000`)."""
    connection.execute(
        "INSERT INTO Images (id, album, name, status, category) VALUES (?, ?, ?, ?, ?)",
        (image_id, album_id, name, status, category),
    )
    if taken is not None:
        connection.execute(
            "INSERT INTO ImageInformation (imageid, creationDate) VALUES (?, ?)",
            (image_id, taken),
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


def make_junction(link: Path, target: Path) -> None:
    """Uma junção do Windows: o atalho para pasta que se cria sem permissão de administrador."""
    subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True, capture_output=True
    )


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


SCENE_MARGIN = 150
# O pHash e a miniatura de 320 px olham a imagem reduzida: 1000x750 separa cópia, rajada e foto
# diferente com as mesmas margens que 2000x1500 e custa um quarto.
PHOTO_SIZE = (1000, 750)


def scene(
    seed: int,
    size: tuple[int, int] = PHOTO_SIZE,
    *,
    shift: tuple[float, float] = (0, 0),
    brightness: float = 1.0,
    take: int = 0,
) -> Image.Image:
    """Uma cena sintética com textura de foto: gradiente, formas e ruído, de semente fixa. Mesma
    semente e `shift` diferente dão a mesma cena vista de uma posição um pouco deslocada (fração
    do tamanho), como duas fotos seguidas de uma rajada; `take` troca o ruído do sensor."""
    width, height = size
    canvas = (width + 2 * SCENE_MARGIN, height + 2 * SCENE_MARGIN)
    rng = random.Random(seed)
    top = np.array([rng.randrange(256) for _ in range(3)], dtype=np.float32)
    bottom = np.array([rng.randrange(256) for _ in range(3)], dtype=np.float32)
    ramp = np.linspace(0, 1, canvas[1], dtype=np.float32)[:, None, None]
    gradient = top + (bottom - top) * ramp
    image = Image.fromarray(np.broadcast_to(gradient, (canvas[1], canvas[0], 3)).astype(np.uint8))
    draw = ImageDraw.Draw(image)
    for _ in range(40):
        color = tuple(rng.randrange(256) for _ in range(3))
        x, y = rng.randrange(canvas[0]), rng.randrange(canvas[1])
        w, h = rng.randrange(60, 500), rng.randrange(60, 400)
        if rng.random() < 0.5:
            draw.ellipse((x, y, x + w, y + h), fill=color)
        else:
            draw.rectangle((x, y, x + w, y + h), fill=color)
    image = image.filter(ImageFilter.GaussianBlur(6))
    # Os detalhes finos (folhagem, tecido, letras) vêm depois do desfoque, com as bordas nítidas.
    draw = ImageDraw.Draw(image)
    for _ in range(600):
        color = tuple(rng.randrange(256) for _ in range(3))
        x, y = rng.randrange(canvas[0]), rng.randrange(canvas[1])
        w, h = rng.randrange(4, 40), rng.randrange(4, 40)
        draw.rectangle((x, y, x + w, y + h), fill=color)
    image = image.filter(ImageFilter.GaussianBlur(1.2))
    left = SCENE_MARGIN + round(shift[0] * width)
    upper = SCENE_MARGIN + round(shift[1] * height)
    pixels = np.asarray(image.crop((left, upper, left + width, upper + height)), dtype=np.float32)
    # O ruído é o do sensor: cada tomada tem o seu, de semente fixa.
    noise = np.random.default_rng([seed, take]).normal(0, 4, pixels.shape).astype(np.float32)
    return Image.fromarray(np.clip(pixels * brightness + noise, 0, 255).astype(np.uint8))


def encode(image: Image.Image, fmt: str = "JPEG", **options: object) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format=fmt, **options)
    return buffer.getvalue()


def lm_studio_model(model_id: str, state: str, type_: str = "vlm") -> dict[str, Any]:
    """Uma entrada de `GET /api/v0/models` do LM Studio."""
    return {"id": model_id, "object": "model", "type": type_, "state": state}


def fake_model_server(
    *,
    listed: Sequence[str] = (),
    lm_studio: Sequence[dict[str, Any]] | None = None,
    chat: Callable[[httpx.Request], httpx.Response] | None = None,
    embeddings: Callable[[httpx.Request], httpx.Response] | None = None,
    requests: list[httpx.Request] | None = None,
) -> Callable[[httpx.Request], httpx.Response]:
    """O servidor do modelo falso: `/v1/models` lista `listed`; `/api/v0/models` (só no LM Studio)
    devolve `lm_studio` e, sem ele, é 404; `chat/completions` vai para `chat` e `embeddings` para
    `embeddings`."""

    def handler(request: httpx.Request) -> httpx.Response:
        if requests is not None:
            requests.append(request)
        path = request.url.path
        if path == "/api/v0/models":
            if lm_studio is None:
                return httpx.Response(404, json={"error": "Unexpected endpoint or method."})
            return httpx.Response(200, json={"object": "list", "data": list(lm_studio)})
        if path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": name} for name in listed]})
        if path == "/v1/chat/completions" and chat is not None:
            return chat(request)
        if path == "/v1/embeddings" and embeddings is not None:
            return embeddings(request)
        return httpx.Response(404)

    return handler


NEW_TAG = "novo"


def group_answer(
    group_tag: str,
    description: str = "Um grupo.",
    *,
    outliers: Sequence[tuple[int, str]] = (),
    new_tag: tuple[str, str] | None = None,
    ideal_tag: str | None = None,
    kind: str | None = None,
    missing: str = "",
    guesses: Sequence[str] = (),
    alternatives: Sequence[str] = (),
    confidence: str = "high",
    attention: str = "",
) -> str:
    """A resposta do modelo sobre um grupo, no protocolo da D13, na ordem em que o modelo gera.
    `group_tag` igual a `NEW_TAG` é a resposta de tag nova, cuja tag ideal é `new_tag` como
    `Ramo/Nome`; qualquer outro valor é a tag escolhida. `ideal_tag` dá o texto da tag ideal."""
    is_new = group_tag == NEW_TAG
    if ideal_tag is None:
        ideal_tag = "/".join(part for part in new_tag or () if part)
    return json.dumps(
        {
            "description": description,
            "ideal_tag": ideal_tag,
            "kind": kind or ("new" if is_new else "existing"),
            "tag": "" if is_new else group_tag,
            "missing": missing,
            "guesses": list(guesses),
            "alternatives": list(alternatives),
            "confidence": confidence,
            "attention": attention,
            "outliers": [{"number": number, "tag": tag} for number, tag in outliers],
        },
        ensure_ascii=False,
    )


class FakeEmbedder:
    """O embedder dos testes: o vetor é a cor média da imagem, normalizada; fotos da mesma cor são
    vizinhas. Conta as chamadas para o teste conferir o que foi recalculado."""

    model_name = EMBEDDING_MODEL

    def __init__(self) -> None:
        self.embedded: list[Path | bytes] = []

    def embed(self, source: Path | bytes) -> np.ndarray:
        try:
            with Image.open(io.BytesIO(source) if isinstance(source, bytes) else source) as image:
                red, green, blue = image.convert("RGB").resize((1, 1)).getpixel((0, 0))  # type: ignore[misc]
        except OSError as error:
            raise MediaError("A imagem não abre.") from error
        self.embedded.append(source)
        vector = np.array([red + 1, green + 1, blue + 1], dtype=np.float32)
        return vector / np.linalg.norm(vector)


class FakeEmbedderLoader:
    """O carregador que entrega o `FakeEmbedder`, ou falha com o motivo dado."""

    def __init__(self, embedder: ImageEmbedder | None = None, *, error: str | None = None) -> None:
        self.embedder: ImageEmbedder = embedder or FakeEmbedder()
        self.error = error

    def load(self, context: JobContext) -> ImageEmbedder:
        if self.error is not None:
            raise EmbeddingError(self.error)
        return self.embedder


def start_job(
    runner: JobRunner,
    kind: JobKind,
    subject_id: int | None,
    *,
    done: int,
    total: int,
    work: Work,
    phase: str | None = None,
) -> JobInfo:
    """Pede ao executor um trabalho com o plano já pronto."""
    return runner.submit(
        kind,
        lambda: Prepared(total=total, work=work, subject_id=subject_id, done=done, phase=phase),
        subject_id=subject_id,
    )


def blocked_until(release: threading.Event) -> Work:
    """Um trabalho que só termina quando o teste libera."""

    def work(context: JobContext) -> None:
        release.wait(10)

    return work


def make_video(
    path: Path,
    *extra: str,
    creation_time: str | None = None,
    seconds: float = 1,
    size: str = "160x120",
) -> Path:
    """Um vídeo sintético do ffmpeg (a imagem de teste `testsrc`, 10 quadros por segundo), com o
    `creation_time` do contêiner quando dado ("2024-01-31T15:30:00Z"); `extra` são opções de saída
    do ffmpeg. O teste pula quando o ffmpeg não está no PATH."""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        pytest.skip("o ffmpeg não está no PATH")
    metadata = ["-metadata", f"creation_time={creation_time}"] if creation_time else []
    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"testsrc=size={size}:rate=10:duration={seconds}",
            "-c:v",
            "mpeg4",
            *metadata,
            *extra,
            "-y",
            str(path),
        ],
        check=True,
    )
    return path


def make_database_with_revision(path: Path, revision: str) -> None:
    """Um banco do estado de outra versão: a tabela do Alembic com a revision e uma com dados."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
        connection.execute("INSERT INTO alembic_version VALUES (?)", (revision,))
        connection.execute("CREATE TABLE job (id INTEGER PRIMARY KEY, kind VARCHAR)")
        connection.execute("INSERT INTO job VALUES (1, 'evaluation')")
        connection.commit()
