"""O catálogo da Biblioteca no modo sem o digiKam: as mídias das pastas, com as tags lidas dos
sidecars e a data, montado no mesmo formato que o leitor do banco do digiKam entrega ao resto do
app. A lista de tags vem do estado (a que o app cuida), não dos sidecars."""

import os
import threading
from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import datetime
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..digikam.db import AlbumRoot, DigikamLibrary, MediaItem, MediaKind, Tag
from ..inventory.dates import resolve_date
from ..inventory.photo import read_exif_date
from ..journal import SIDECAR_SUFFIX
from ..mediafiles import SourceFile, iter_source_files
from ..state import SQL_IN_BATCH, StateDatabase
from ..xmp import Runner, SidecarContent, key_of, read_sidecars
from .models import FolderMedia
from .tags import is_empty, list_tag_paths, parent_of, seed_tags

# A raiz única do catálogo: a Biblioteca.
ROOT_ID = 1
ROOT_IDENTIFIER = "folders"

# Duas leituras ao mesmo tempo (uma tela e um trabalho) gravariam o mesmo cache: uma por vez.
_refresh_lock = threading.Lock()


def list_media_files(library: str) -> list[SourceFile]:
    """As fotos e os vídeos da Biblioteca e das subpastas, com o caminho normalizado; o resto (os
    sidecars inclusive) fica de fora."""
    return [
        SourceFile(os.path.normpath(file.path), file.size, file.mtime_ns, file.kind)
        for file in iter_source_files(library)
        if file.kind != "other"
    ]


def _sidecar_stat(path: str) -> tuple[int, int] | None:
    try:
        info = os.stat(path + SIDECAR_SUFFIX)
    except OSError:
        return None
    return info.st_size, info.st_mtime_ns


def tags_of(content: SidecarContent | None) -> list[str]:
    """As tags do sidecar: o `XMP-digiKam:TagsList`; sem ele, o `XMP-lr:HierarchicalSubject`."""
    if content is None:
        return []
    found = content.tags or content.subjects
    return sorted({tag.strip() for tag in found if tag.strip()})


def _taken_at(file: SourceFile) -> datetime:
    exif = read_exif_date(Path(file.path)) if file.kind == "photo" else None
    return resolve_date(os.path.basename(file.path), file.mtime_ns, exif).value


def refresh_catalog(database: StateDatabase, runner: Runner, library: str) -> None:
    """Deixa o cache igual às pastas de agora: a mídia que saiu da Biblioteca sai do cache, e só a
    mídia nova ou mudada (a mídia ou o sidecar, pelo tamanho e pelo mtime) é lida de novo, com os
    sidecars num lote só. A linha que continua mantém o `id`. `XmpError` quando o exiftool não
    lê; `FileNotFoundError` quando a Biblioteca não está no disco (o HD desconectado), que deixa o
    cache como estava em vez de esvaziá-lo."""
    if not os.path.isdir(library):
        raise FileNotFoundError(f"A Biblioteca não foi encontrada: {library}.")
    with _refresh_lock:
        files = list_media_files(library)
        with database.session() as session:
            rows = {row.path: row for row in session.scalars(select(FolderMedia))}
            wanted = {file.path for file in files}
            gone = [row.id for path, row in rows.items() if path not in wanted]
            for start in range(0, len(gone), SQL_IN_BATCH):
                chunk = gone[start : start + SQL_IN_BATCH]
                session.execute(delete(FolderMedia).where(FolderMedia.id.in_(chunk)))

            pending: list[tuple[SourceFile, tuple[int, int] | None]] = []
            for file in files:
                sidecar = _sidecar_stat(file.path)
                row = rows.get(file.path)
                if row is not None and (
                    row.size,
                    row.mtime_ns,
                    row.sidecar_size,
                    row.sidecar_mtime_ns,
                ) == (file.size, file.mtime_ns, *(sidecar or (None, None))):
                    continue
                pending.append((file, sidecar))

            to_read = [file.path + SIDECAR_SUFFIX for file, sidecar in pending if sidecar]
            contents = read_sidecars(runner, to_read) if to_read else {}
            for file, sidecar in pending:
                row = rows.get(file.path)
                media_changed = row is None or (row.size, row.mtime_ns) != (
                    file.size,
                    file.mtime_ns,
                )
                if row is None:
                    row = FolderMedia(path=file.path, tags=[])
                    session.add(row)
                row.size, row.mtime_ns, row.kind = file.size, file.mtime_ns, file.kind
                row.sidecar_size, row.sidecar_mtime_ns = sidecar or (None, None)
                content = contents.get(key_of(file.path + SIDECAR_SUFFIX)) if sidecar else None
                row.tags = tags_of(content)
                if media_changed:
                    row.taken_at = _taken_at(file)
            session.commit()


def _usage(
    items: Iterable[MediaItem], tag_ids: dict[str, int], parents: dict[int, int]
) -> Counter[int]:
    """Quantas mídias têm cada tag da lista dada direto e nenhuma tag abaixo dela, como no
    digiKam: a tag-pai que vem junto com uma filha na mesma mídia só repete a filha."""
    usage: Counter[int] = Counter()
    for item in items:
        ids = {tag_ids[tag] for tag in item.tags if tag in tag_ids}
        covered: set[int] = set()
        for tag_id in ids:
            parent = parents.get(tag_id, 0)
            while parent and parent not in covered:
                covered.add(parent)
                parent = parents.get(parent, 0)
        usage.update(ids - covered)
    return usage


def _catalog_items(session: Session) -> tuple[MediaItem, ...]:
    """As mídias do cache que têm ao menos uma tag, em ordem de id."""
    rows = session.scalars(select(FolderMedia).order_by(FolderMedia.id))
    kinds: dict[str, MediaKind] = {"photo": "photo", "video": "video"}
    return tuple(
        MediaItem(row.id, kinds[row.kind], Path(row.path), tuple(sorted(row.tags)), row.taken_at)
        for row in rows
        if row.tags and row.kind in kinds
    )


def build_tags(
    ids_by_path: dict[str, int], items: Sequence[MediaItem]
) -> tuple[tuple[Tag, ...], tuple[Tag, ...], tuple[Tag, ...]]:
    """A árvore da lista do app, a parte sugerível (a folha e a tag já dada direto a alguma mídia,
    a mesma regra da árvore do digiKam) e a parte que organiza filhas."""
    parents = {tag_id: ids_by_path.get(parent_of(path), 0) for path, tag_id in ids_by_path.items()}
    usage = _usage(items, ids_by_path, parents)
    with_children = {parent for parent in parents.values() if parent}
    tags = tuple(
        Tag(tag_id, parents[tag_id], path.rsplit("/", 1)[-1], path, usage.get(tag_id, 0))
        for path, tag_id in sorted(ids_by_path.items(), key=lambda pair: pair[1])
    )
    suggestible = tuple(tag for tag in tags if tag.usage > 0 or tag.id not in with_children)
    branches = tuple(tag for tag in tags if tag.id in with_children)
    return tags, suggestible, branches


def read_folder_library(
    database: StateDatabase, runner: Runner, library: str, *, with_items: bool = True
) -> DigikamLibrary:
    """O catálogo da Biblioteca. Com `with_items`, as pastas são relidas (só o que mudou); sem, vale
    o cache da última leitura, a não ser com a lista de tags vazia, que as pastas semeiam."""
    with database.session() as session:
        must_refresh = with_items or is_empty(session)
    if must_refresh:
        refresh_catalog(database, runner, library)
    with database.session() as session:
        cached = _catalog_items(session)
        seed_tags(session, [tag for item in cached for tag in item.tags])
        ids_by_path = list_tag_paths(session)
    tags, suggestible, branches = build_tags(ids_by_path, cached)
    folder = os.path.normpath(library)
    root = AlbumRoot(ROOT_ID, ROOT_IDENTIFIER, folder, Path(folder))
    return DigikamLibrary(
        schema_version=None,
        tags=tags,
        suggestible_tags=suggestible,
        branch_tags=branches,
        person_tags=(),
        roots=(root,),
        items=cached if with_items else (),
        warnings=(),
    )
