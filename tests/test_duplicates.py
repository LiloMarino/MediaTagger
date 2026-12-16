import hashlib
import io
import os
import random
import shutil
import subprocess
from pathlib import Path
from urllib.parse import quote

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import aliased

from backend import tools
from backend.config import (
    DEFAULT_PHASH_LIMIT,
    AppConfig,
    DigikamConfig,
    DuplicatesConfig,
    PathsConfig,
    save_config,
)
from backend.duplicates.service import similarity_percent
from backend.inventory import duplicates, ffmpeg, library, service
from backend.inventory.duplicates import MediaRecord, compute_groups
from backend.inventory.models import (
    DuplicateMember,
    DuplicateRound,
    InventoryItem,
    LibraryHash,
)
from backend.inventory.similarity import ThumbnailComparer
from backend.inventory.thumbnails import original_thumbnail_path
from backend.jobs import Job
from backend.mediafiles import SourceFile
from backend.state import StateDatabase
from helpers import (
    ORIGIN,
    add_album,
    add_image,
    add_root,
    create_digikam_db,
    digikam_connection,
    encode,
    make_video,
    scene,
)

RUN = "/api/inventory/run"
SUMMARY = "/api/inventory/summary"
PHASES = ["Inventário da entrada", "Hashes da Biblioteca", "Duplicatas"]


# --- os grupos a partir de registros (componentes, referência e papel de cada mídia) ---------


def phash_with_bits(count: int) -> str:
    """O pHash de 64 bits com `count` bits ligados: a distância dele ao zero é `count`."""
    return f"{(1 << count) - 1:016x}"


def record(
    path: str,
    *,
    item_id: int | None = None,
    content: str | None = None,
    bits: int | None = 0,
    kind: str = "photo",
    size: tuple[int, int] = (100, 100),
    bytes_size: int = 1000,
    captured: float = 0.0,
) -> MediaRecord:
    return MediaRecord(
        item_id,
        path,
        kind,
        content or f"conteudo-{path}",
        None if bits is None else phash_with_bits(bits),
        *size,
        None,
        bytes_size,
        captured,
    )


def inbox_record(
    name: str,
    item_id: int,
    *,
    content: str | None = None,
    bits: int | None = 0,
    kind: str = "photo",
    size: tuple[int, int] = (100, 100),
    bytes_size: int = 1000,
    captured: float = 0.0,
) -> MediaRecord:
    return record(
        f"Entrada/{name}",
        item_id=item_id,
        content=content,
        bits=bits,
        kind=kind,
        size=size,
        bytes_size=bytes_size,
        captured=captured,
    )


def library_record(
    name: str,
    *,
    content: str | None = None,
    bits: int | None = 0,
    kind: str = "photo",
    size: tuple[int, int] = (100, 100),
) -> MediaRecord:
    return record(f"Biblioteca/{name}", content=content, bits=bits, kind=kind, size=size)


def accept_all(first: MediaRecord, second: MediaRecord) -> bool:
    return True


def compute(
    inbox: list[MediaRecord],
    library: list[MediaRecord],
    limit: int,
    confirm: duplicates.Confirm = accept_all,
    kept: frozenset[int] = frozenset(),
    chosen: dict[str, str] | None = None,
    max_similarity: int = 100,
) -> list[duplicates.FoundGroup]:
    """`compute_groups` com a conferência que aceita todo par, salvo quando o teste passa a sua."""
    return compute_groups(inbox, library, limit, confirm, kept, chosen, max_similarity)


def by_id(groups: list[duplicates.FoundGroup]) -> dict[int, tuple[str, str, str, int]]:
    """As cópias que podem sair: (caminho da referência, onde ela está, tipo, distância)."""
    return {
        member.record.item_id: (
            group.members[0].record.path,
            group.members[0].location,
            member.kind,
            member.distance,
        )
        for group in groups
        for member in group.members
        if member.role == "copy" and member.record.item_id is not None
    }


def roles(group: duplicates.FoundGroup) -> dict[str, str]:
    return {member.record.path: member.role for member in group.members}


def test_an_item_with_the_content_hash_of_the_library_is_an_exact_copy_of_it() -> None:
    groups = compute(
        [inbox_record("a.jpg", 1, content="x", bits=30), inbox_record("b.jpg", 2, bits=40)],
        [library_record("2024/a.jpg", content="x", bits=0)],
        limit=4,
    )

    assert by_id(groups) == {1: ("Biblioteca/2024/a.jpg", "library", "exact", 0)}


def test_an_exact_group_inside_the_inbox_keeps_the_larger_resolution_first() -> None:
    groups = compute(
        [
            inbox_record("a.jpg", 1, content="x", size=(100, 100)),
            inbox_record("b.jpg", 2, content="x", size=(400, 300)),
            inbox_record("c.jpg", 3, content="x", size=(200, 200)),
        ],
        [],
        limit=4,
    )

    assert by_id(groups) == {
        1: ("Entrada/b.jpg", "inbox", "exact", 0),
        3: ("Entrada/b.jpg", "inbox", "exact", 0),
    }


def test_a_resolution_tie_goes_to_the_larger_file_then_the_oldest_then_the_path() -> None:
    bigger_file = compute(
        [
            inbox_record("a.jpg", 1, content="x", bytes_size=10),
            inbox_record("b.jpg", 2, content="x", bytes_size=20),
        ],
        [],
        limit=4,
    )
    oldest = compute(
        [
            inbox_record("a.jpg", 1, content="x", captured=500.0),
            inbox_record("b.jpg", 2, content="x", captured=100.0),
        ],
        [],
        limit=4,
    )
    path = compute(
        [inbox_record("b.jpg", 2, content="x"), inbox_record("a.jpg", 1, content="x")],
        [],
        limit=4,
    )

    assert by_id(bigger_file) == {1: ("Entrada/b.jpg", "inbox", "exact", 0)}
    assert by_id(oldest) == {1: ("Entrada/b.jpg", "inbox", "exact", 0)}
    assert by_id(path) == {2: ("Entrada/a.jpg", "inbox", "exact", 0)}


def test_the_library_copy_is_the_reference_even_if_smaller() -> None:
    groups = compute(
        [inbox_record("grande.jpg", 1, bits=1, size=(4000, 3000))],
        [library_record("pequena.jpg", bits=0, size=(100, 100))],
        limit=4,
    )

    assert by_id(groups) == {1: ("Biblioteca/pequena.jpg", "library", "perceptual", 1)}


def test_a_group_with_only_library_copies_does_not_exist() -> None:
    groups = compute(
        [inbox_record("outra.jpg", 1, bits=40)],
        [library_record("a.jpg", content="x"), library_record("b.jpg", content="x")],
        limit=4,
    )

    assert groups == []


def test_two_library_copies_in_a_group_stay_protected_and_one_of_them_is_the_reference() -> None:
    # A foto da entrada fica a 2 bits das duas da Biblioteca, que entre si diferem em 4.
    groups = compute(
        [inbox_record("a.jpg", 1, bits=2)],
        [library_record("b.jpg", bits=0), library_record("c.jpg", bits=4)],
        limit=2,
    )

    assert len(groups) == 1
    assert roles(groups[0]) == {
        "Biblioteca/b.jpg": "reference",
        "Biblioteca/c.jpg": "protected",
        "Entrada/a.jpg": "copy",
    }


def test_a_video_has_only_the_exact_comparison() -> None:
    groups = compute(
        [
            inbox_record("a.mp4", 1, kind="video", bits=None, content="v"),
            inbox_record("b.mp4", 2, kind="video", bits=None, content="v"),
            inbox_record("c.mp4", 3, kind="video", bits=None),
        ],
        [library_record("d.mp4", kind="video", bits=None)],
        limit=64,
    )

    assert by_id(groups) == {2: ("Entrada/a.mp4", "inbox", "exact", 0)}


def test_the_phash_limit_is_inclusive() -> None:
    at_the_limit = compute(
        [inbox_record("a.jpg", 1, bits=4)], [library_record("x.jpg", bits=0)], limit=4
    )
    past_the_limit = compute(
        [inbox_record("a.jpg", 1, bits=5)], [library_record("x.jpg", bits=0)], limit=4
    )

    assert by_id(at_the_limit) == {1: ("Biblioteca/x.jpg", "library", "perceptual", 4)}
    assert past_the_limit == []


def test_a_chain_of_close_photos_is_one_group_with_the_distance_to_the_reference() -> None:
    # a e b diferem em 3 bits, b e c em 3, a e c em 6: acima do limite entre si, mas ligadas por b.
    groups = compute(
        [
            inbox_record("a.jpg", 1, bits=0, size=(400, 300)),
            inbox_record("b.jpg", 2, bits=3, size=(200, 200)),
            inbox_record("c.jpg", 3, bits=6, size=(100, 100)),
            inbox_record("d.jpg", 4, bits=40),
        ],
        [],
        limit=3,
    )

    assert len(groups) == 1
    assert by_id(groups) == {
        2: ("Entrada/a.jpg", "inbox", "perceptual", 3),
        3: ("Entrada/a.jpg", "inbox", "perceptual", 6),
    }


def test_a_photo_close_to_two_library_photos_joins_them_in_one_group() -> None:
    groups = compute(
        [inbox_record("a.jpg", 1, bits=2)],
        [library_record("b.jpg", bits=0), library_record("c.jpg", bits=4)],
        limit=2,
    )

    assert [len(group.members) for group in groups] == [3]


def test_an_exact_and_a_perceptual_neighbor_end_up_in_the_same_group() -> None:
    groups = compute(
        [
            # a e b são exatas entre si; c é só parecida com a.
            inbox_record("a.jpg", 1, content="x", bits=0, size=(200, 200)),
            inbox_record("b.jpg", 2, content="x", bits=0, size=(100, 100)),
            inbox_record("c.jpg", 3, bits=1, size=(50, 50)),
        ],
        [],
        limit=4,
    )

    assert by_id(groups) == {
        2: ("Entrada/a.jpg", "inbox", "exact", 0),
        3: ("Entrada/a.jpg", "inbox", "perceptual", 1),
    }


def test_the_maximum_similarity_takes_the_exact_copy_out_and_keeps_the_similar_one() -> None:
    inbox = [
        # a é a referência; b é idêntica (100%) e c parecida com 3 bits (95%).
        inbox_record("a.jpg", 1, content="x", bits=0, size=(200, 200)),
        inbox_record("b.jpg", 2, content="x", bits=0, size=(100, 100)),
        inbox_record("c.jpg", 3, bits=3, size=(50, 50)),
    ]

    without_cut = compute(inbox, [], limit=4)
    cut_at_99 = compute(inbox, [], limit=4, max_similarity=99)

    assert set(by_id(without_cut)) == {2, 3}
    assert by_id(cut_at_99) == {3: ("Entrada/a.jpg", "inbox", "perceptual", 3)}
    assert [member.record.path for member in cut_at_99[0].members] == [
        "Entrada/a.jpg",
        "Entrada/c.jpg",
    ]


def test_the_maximum_similarity_cuts_by_member_and_is_inclusive() -> None:
    inbox = [
        inbox_record("a.jpg", 1, bits=0, size=(200, 200)),
        inbox_record("b.jpg", 2, bits=1, size=(100, 100)),
        inbox_record("c.jpg", 3, bits=4, size=(50, 50)),
    ]

    # b tem 98% e c tem 94%: o máximo de 98 mantém os dois; o de 97 tira b.
    assert set(by_id(compute(inbox, [], limit=4, max_similarity=98))) == {2, 3}
    assert set(by_id(compute(inbox, [], limit=4, max_similarity=97))) == {3}


def test_a_group_with_only_exact_copies_does_not_exist_below_100_of_maximum() -> None:
    groups = compute(
        [
            inbox_record("a.jpg", 1, content="x", size=(200, 200)),
            inbox_record("b.jpg", 2, content="x", size=(100, 100)),
        ],
        [library_record("l.jpg", content="x")],
        limit=4,
        max_similarity=99,
    )

    assert groups == []


def rejecting(*pairs: tuple[str, str]) -> duplicates.Confirm:
    """Uma conferência que reprova só os pares dados (pelos caminhos) e aceita o resto."""
    rejected = {frozenset(pair) for pair in pairs}

    def confirm(first: MediaRecord, second: MediaRecord) -> bool:
        return frozenset((first.path, second.path)) not in rejected

    return confirm


def test_a_pair_the_check_rejects_does_not_link_the_photos() -> None:
    inbox = [inbox_record("a.jpg", 1, bits=2)]
    library = [library_record("perto.jpg", bits=1), library_record("segundo.jpg", bits=0)]

    groups = compute(inbox, library, 4, rejecting(("Entrada/a.jpg", "Biblioteca/perto.jpg")))

    # A reprovada fica fora; a segunda liga a foto, com a distância do pHash dela.
    assert by_id(groups) == {1: ("Biblioteca/segundo.jpg", "library", "perceptual", 2)}
    assert [len(group.members) for group in groups] == [2]


def test_without_a_pair_that_passes_the_check_there_is_no_group() -> None:
    pool = [
        inbox_record("a.jpg", 1, bits=0, size=(4000, 3000)),
        inbox_record("b.jpg", 2, bits=1, size=(1600, 1200)),
    ]

    assert compute(pool, [library_record("c.jpg", bits=2)], 4, lambda first, second: False) == []


def test_the_exact_copies_do_not_go_through_the_check() -> None:
    groups = compute(
        [inbox_record("a.jpg", 1, content="x"), inbox_record("b.jpg", 2, content="x")],
        [library_record("c.jpg", content="x")],
        4,
        lambda first, second: False,
    )

    assert set(by_id(groups)) == {1, 2}


def test_the_check_only_runs_for_pairs_that_would_join_two_groups() -> None:
    calls: list[tuple[str, str]] = []

    def confirm(first: MediaRecord, second: MediaRecord) -> bool:
        calls.append((first.path, second.path))
        return True

    compute(
        [inbox_record(f"{name}.jpg", index, bits=index) for index, name in enumerate("abc", 1)],
        [],
        limit=4,
        confirm=confirm,
    )

    # a-b e b-c ligam; a-c já estão no mesmo grupo e não precisam da conferência.
    assert len(calls) == 2


def test_a_kept_photo_is_never_a_copy_but_stays_in_the_group() -> None:
    # `k` fica a 3 bits de `p` e a 4 bits de `x`; `x` fica a 7 bits de `p`.
    p, k, x = (
        record("p.jpg", item_id=1, bits=0, size=(300, 300)),
        record("k.jpg", item_id=2, bits=3, size=(200, 200)),
        record("x.jpg", item_id=3, bits=7, size=(100, 100)),
    )

    without_keep = compute([p, k, x], [], 4)
    with_keep = compute([p, k, x], [], 4, kept=frozenset({2}))

    assert set(by_id(without_keep)) == {2, 3}
    assert by_id(with_keep) == {3: ("p.jpg", "inbox", "perceptual", 7)}
    assert roles(with_keep[0]) == {"p.jpg": "reference", "k.jpg": "protected", "x.jpg": "copy"}


def test_a_group_where_every_inbox_copy_was_kept_does_not_exist() -> None:
    groups = compute(
        [
            inbox_record("a.jpg", 1, content="x", size=(200, 200)),
            inbox_record("b.jpg", 2, content="x"),
        ],
        [],
        limit=4,
        kept=frozenset({2}),
    )

    assert groups == []


def test_the_chosen_reference_wins_while_the_group_has_no_library_copy() -> None:
    inbox = [
        inbox_record("a.jpg", 1, content="x", size=(400, 300)),
        inbox_record("b.jpg", 2, content="x"),
    ]
    key = duplicates.group_key(["Entrada/a.jpg", "Entrada/b.jpg"])

    groups = compute(inbox, [], 4, chosen={key: "Entrada/b.jpg"})
    with_library = compute(inbox, [library_record("c.jpg", content="x")], 4, chosen={key: "x"})
    stale = compute(inbox, [], 4, chosen={key: "Entrada/outra.jpg"})

    assert by_id(groups) == {1: ("Entrada/b.jpg", "inbox", "exact", 0)}
    assert set(by_id(with_library)) == {1, 2}
    assert by_id(stale) == {2: ("Entrada/a.jpg", "inbox", "exact", 0)}


def test_the_group_key_depends_only_on_the_set_of_paths() -> None:
    assert duplicates.group_key(["b", "a"]) == duplicates.group_key(["a", "b"])
    assert duplicates.group_key(["a", "b"]) != duplicates.group_key(["a", "b", "c"])


def test_the_matrix_blocks_give_the_same_groups_as_one_big_matrix(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rng = np.random.default_rng(7)
    values = [int(v) for v in rng.integers(0, 2**63, size=60, dtype=np.uint64)]
    inbox = [
        MediaRecord(i, f"Entrada/{i:03}.jpg", "photo", f"c{i}", f"{v:016x}", 10 + i, 10)
        for i, v in enumerate(values[:40])
    ]
    # Parte da Biblioteca fica a poucos bits de uma foto da entrada, para haver grupos.
    library_values = values[40:] + [v ^ 0b101 for v in values[:10]]
    library_records = [
        MediaRecord(None, f"Biblioteca/{i:03}.jpg", "photo", f"l{i}", f"{v:016x}", 10, 10)
        for i, v in enumerate(library_values)
    ]
    whole = compute(inbox, library_records, limit=4)

    monkeypatch.setattr(duplicates, "MATRIX_CELLS", 7)
    blocks = compute(inbox, library_records, limit=4)

    assert len(whole) >= 10
    assert by_id(blocks) == by_id(whole)


@pytest.mark.parametrize("count", [1, 8, 25])
@pytest.mark.parametrize("seed", range(6))
def test_the_components_of_the_seeds_are_the_ones_of_the_full_search(
    seed: int, count: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(duplicates, "MATRIX_CELLS", 40)
    rng = random.Random(seed)
    inbox = [
        inbox_record(
            f"i{n:02d}.jpg",
            n,
            content=f"c{rng.randrange(25)}",
            bits=rng.choice([0, 1, 2, 3, 6, 8, 12, None]),
            kind=rng.choice(["photo", "photo", "photo", "video"]),
        )
        for n in range(30)
    ]
    library = [
        library_record(f"l{n:02d}.jpg", content=f"l{rng.randrange(25)}", bits=rng.choice([0, 4, 9]))
        for n in range(12)
    ]

    def confirm(first: MediaRecord, second: MediaRecord) -> bool:
        return (sum(map(ord, first.path)) + sum(map(ord, second.path))) % 3 != 0

    def parts(found: list[list[MediaRecord]]) -> set[frozenset[str]]:
        return {frozenset(record.path for record in part) for part in found}

    full = parts(duplicates.connected_media(inbox, library, 3, confirm))
    seeds = [record.path for record in rng.sample([*inbox, *library], count)]

    from_seeds = parts(duplicates.connected_media(inbox, library, 3, confirm, seeds))

    assert from_seeds == {part for part in full if part & set(seeds)}


def test_similarity_is_100_for_exact_and_falls_with_the_distance() -> None:
    assert similarity_percent("exact", 0) == 100
    assert similarity_percent("perceptual", 0) == 99
    assert similarity_percent("perceptual", 2) == 97
    assert similarity_percent("perceptual", 16) == 75
    assert similarity_percent("perceptual", 64) == 0


# --- a Entrada de ponta a ponta -------------------------------------------------------------


class Workspace:
    """A entrada, a Biblioteca e o banco do digiKam sintéticos numa pasta temporária."""

    def __init__(self, root: Path) -> None:
        self.inbox = root / "Entrada"
        self.inbox.mkdir()
        self.library = root / "Biblioteca" / "2024"
        self.library.mkdir(parents=True)
        self.database = create_digikam_db(root / "digikam4.db")
        self._next_id = 1
        base = root / "Biblioteca"
        with digikam_connection(self.database) as connection:
            add_root(connection, 1, f"volumeid:?path={quote(base.as_posix(), safe='/:')}", "")
            add_album(connection, 1, 1, "/2024")

    def configure(
        self, *, digikam: bool = True, limit: int = DEFAULT_PHASH_LIMIT, max_similarity: int = 100
    ) -> None:
        save_config(
            AppConfig(
                digikam=DigikamConfig(database=str(self.database) if digikam else ""),
                paths=PathsConfig(inbox=str(self.inbox), library=str(self.library)),
                duplicates=DuplicatesConfig(phash_limit=limit, max_similarity=max_similarity),
            )
        )

    def put(self, name: str, content: bytes) -> Path:
        path = self.inbox / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def add_to_library(
        self, name: str, content: bytes, *, on_disk: bool = True, category: int = 1
    ) -> int:
        image_id = self._next_id
        self._next_id += 1
        with digikam_connection(self.database) as connection:
            add_image(connection, image_id, 1, name, category=category)
        if on_disk:
            (self.library / name).write_bytes(content)
        return image_id

    def drop_from_library(self, image_id: int) -> None:
        with digikam_connection(self.database) as connection:
            connection.execute("DELETE FROM Images WHERE id = ?", (image_id,))


@pytest.fixture
def work(app_dirs: Path) -> Workspace:
    workspace = Workspace(app_dirs)
    workspace.configure()
    return workspace


def run_entry(client: TestClient) -> dict:
    response = client.post(RUN, headers=ORIGIN)
    assert response.status_code == 200, response.text
    client.app.state.jobs.wait(30)  # type: ignore[attr-defined]
    return response.json()


def state(client: TestClient) -> StateDatabase:
    return client.app.state.database  # type: ignore[attr-defined]


def marks_of(client: TestClient) -> dict[str, tuple[str, str, str, int]]:
    """As cópias marcadas pelo nome da mídia: (nome da referência, onde ela está, tipo,
    distância)."""
    with state(client).session() as session:
        reference = aliased(DuplicateMember)
        rows = session.execute(
            select(DuplicateMember, reference)
            .join(
                reference,
                (reference.group_id == DuplicateMember.group_id) & (reference.role == "reference"),
            )
            .where(DuplicateMember.role == "copy")
        )
        return {
            Path(member.path).name: (
                Path(original.path).name,
                original.location,
                member.kind,
                member.distance,
            )
            for member, original in rows
        }


def last_job(client: TestClient) -> Job:
    with state(client).session() as session:
        job = session.query(Job).order_by(Job.id.desc()).first()
        assert job is not None
        return job


def exif_with(date: str) -> Image.Exif:
    exif = Image.Exif()
    exif.get_ifd(0x8769)[0x9003] = date
    return exif


def test_same_image_with_other_metadata_inside_the_file_is_marked_as_an_exact_duplicate(
    make_client, work: Workspace
) -> None:
    pixels = scene(1, (500, 400))
    in_library = encode(pixels, quality=90, exif=exif_with("2023:05:01 10:00:00"))
    in_inbox = encode(pixels, quality=90, exif=exif_with("2024:01:31 15:30:00"))
    work.add_to_library("original.jpg", in_library)
    work.put("copia.jpg", in_inbox)
    work.put("copia_da_copia.jpg", in_inbox)
    assert hashlib.sha256(in_library).digest() != hashlib.sha256(in_inbox).digest()
    client = make_client()

    run_entry(client)

    assert marks_of(client) == {
        "copia.jpg": ("original.jpg", "library", "exact", 0),
        "copia_da_copia.jpg": ("original.jpg", "library", "exact", 0),
    }
    with state(client).session() as session:
        item = session.query(InventoryItem).filter_by(path=str(work.inbox / "copia.jpg")).one()
        # O hash do arquivo segue sendo o dos bytes; o de conteúdo é o que casou.
        assert item.sha256 == hashlib.sha256(in_inbox).hexdigest()
        assert item.content_hash is not None
        member = session.query(DuplicateMember).filter_by(item_id=item.id).one()
        assert member.role == "copy"
        reference = (
            session.query(DuplicateMember)
            .filter_by(group_id=member.group_id, role="reference")
            .one()
        )
        assert reference.path == os.path.normpath(work.library / "original.jpg")
    assert client.get(SUMMARY).json()["duplicates"] == {
        "groups": 1,
        "copies": 2,
        "exact_in_library": 2,
        "exact_in_inbox": 0,
        "perceptual": 0,
        "new": 0,
        "library_compared": True,
    }


def test_the_recompressed_and_shrunk_copy_is_a_perceptual_duplicate_of_the_library_photo(
    make_client, work: Workspace
) -> None:
    base = scene(2)
    work.add_to_library("original.jpg", encode(base, quality=95))
    work.put("whatsapp.jpg", encode(base.resize((800, 600)), quality=75))
    work.put("outra_foto.jpg", encode(scene(3), quality=95))
    client = make_client()

    run_entry(client)

    marks = marks_of(client)
    assert set(marks) == {"whatsapp.jpg"}
    original, location, kind, distance = marks["whatsapp.jpg"]
    assert (original, location, kind) == ("original.jpg", "library", "perceptual")
    assert 0 <= distance <= DEFAULT_PHASH_LIMIT
    summary = client.get(SUMMARY).json()["duplicates"]
    assert (summary["perceptual"], summary["new"]) == (1, 1)


def library_thumbnail(row: LibraryHash) -> Path:
    return original_thumbnail_path(row.path, row.size, row.mtime_ns)


def test_the_round_writes_the_library_thumbnails_and_marks_the_copy_but_not_a_burst(
    make_client, work: Workspace
) -> None:
    base = scene(9)
    work.add_to_library("original.jpg", encode(base, quality=95))
    work.put("copia.jpg", encode(base.resize((800, 600)), quality=75))
    work.put("rajada.jpg", encode(scene(9, shift=(0.005, 0.0035), take=1), quality=95))
    client = make_client()

    run_entry(client)

    assert set(marks_of(client)) == {"copia.jpg"}
    with state(client).session() as session:
        row = session.query(LibraryHash).one()
        assert library_thumbnail(row).is_file()
        burst = session.query(InventoryItem).filter_by(path=str(work.inbox / "rajada.jpg")).one()
        # O pHash da rajada cai dentro do limite: só a conferência das miniaturas a descarta.
        distance = duplicates.hamming(row.phash or "", burst.phash or "")
        assert distance <= DEFAULT_PHASH_LIMIT


def test_inside_the_inbox_the_exact_copy_and_the_smaller_version_point_to_the_best_one(
    make_client, work: Workspace
) -> None:
    base = scene(4)
    big = encode(base, quality=95)
    work.put("a_original.jpg", big)
    work.put("b_copia.jpg", big)
    work.put("c_reduzida.jpg", encode(base.resize((500, 375)), quality=85))
    client = make_client()

    run_entry(client)

    marks = marks_of(client)
    assert marks["b_copia.jpg"] == ("a_original.jpg", "inbox", "exact", 0)
    assert marks["c_reduzida.jpg"][:3] == ("a_original.jpg", "inbox", "perceptual")
    assert "a_original.jpg" not in marks
    summary = client.get(SUMMARY).json()["duplicates"]
    assert (summary["exact_in_inbox"], summary["perceptual"], summary["new"]) == (1, 1, 1)


def test_the_search_with_the_maximum_in_99_drops_the_exact_copies_and_keeps_the_similar_ones(
    make_client, work: Workspace
) -> None:
    base = scene(4)
    big = encode(base, quality=95)
    work.put("a_original.jpg", big)
    work.put("b_copia.jpg", big)
    work.put("c_reduzida.jpg", encode(base.resize((500, 375)), quality=85))
    work.configure(max_similarity=99)
    client = make_client()

    run_entry(client)

    assert set(marks_of(client)) == {"c_reduzida.jpg"}

    work.configure(max_similarity=100)
    assert client.post("/api/duplicates/search", headers=ORIGIN).status_code == 200
    client.app.state.jobs.wait(30)  # type: ignore[attr-defined]
    assert set(marks_of(client)) == {"b_copia.jpg", "c_reduzida.jpg"}


def test_swapping_the_reference_drops_the_copy_that_became_identical_to_the_new_one(
    make_client, work: Workspace
) -> None:
    base = scene(4)
    reduced = encode(base.resize((500, 375)), quality=85)
    work.put("a_original.jpg", encode(base, quality=95))
    work.put("b_reduzida.jpg", reduced)
    work.put("c_reduzida.jpg", reduced)
    work.configure(max_similarity=99)
    client = make_client()
    run_entry(client)
    [group] = client.get("/api/duplicates/groups").json()["groups"]
    assert len(group["members"]) == 3
    new_reference = next(m for m in group["members"] if m["path"].endswith("b_reduzida.jpg"))

    response = client.post(
        f"/api/duplicates/groups/{group['key']}/reference",
        json={"item_id": new_reference["item_id"]},
        headers=ORIGIN,
    )

    assert response.status_code == 204
    [changed] = client.get("/api/duplicates/groups").json()["groups"]
    assert [os.path.basename(m["path"]) for m in changed["members"]] == [
        "b_reduzida.jpg",
        "a_original.jpg",
    ]


def test_the_same_photo_with_another_exif_orientation_is_the_same_exact_duplicate(
    make_client, work: Workspace
) -> None:
    base = scene(5, (500, 300))
    sideways = Image.Exif()
    sideways[0x0112] = 6
    work.put("a_em_pe.png", encode(base, "PNG"))
    work.put(
        "b_deitada.png", encode(base.transpose(Image.Transpose.ROTATE_90), "PNG", exif=sideways)
    )
    client = make_client()

    run_entry(client)

    assert marks_of(client) == {"b_deitada.png": ("a_em_pe.png", "inbox", "exact", 0)}


def test_a_remuxed_video_with_other_metadata_is_an_exact_duplicate(
    make_client, work: Workspace, tmp_path: Path
) -> None:
    work.put("a_video.mp4", make_video(tmp_path / "base.mp4").read_bytes())
    remuxed = work.inbox / "b_remuxado.mp4"
    command = [str(shutil.which("ffmpeg")), "-v", "error", "-i", str(tmp_path / "base.mp4")]
    subprocess.run(
        [*command, "-c", "copy", "-metadata", "title=Outro", "-y", str(remuxed)], check=True
    )
    client = make_client()

    run_entry(client)

    # Entre vídeos de mesmo conteúdo, fica o arquivo maior.
    larger, smaller = sorted(
        ("a_video.mp4", "b_remuxado.mp4"), key=lambda name: -(work.inbox / name).stat().st_size
    )
    assert marks_of(client) == {smaller: (larger, "inbox", "exact", 0)}


def test_a_video_without_ffmpeg_keeps_the_reason_and_is_retried_in_the_next_run(
    make_client, work: Workspace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    work.put("filme.mp4", make_video(tmp_path / "base.mp4").read_bytes())
    client = make_client()
    with monkeypatch.context() as without:
        without.setattr(tools.shutil, "which", lambda name: None)
        run_entry(client)

    with state(client).session() as session:
        item = session.query(InventoryItem).one()
        assert item.content_hash is None
        assert item.failure_reason == ffmpeg.FFMPEG_MISSING_REASON
    assert client.get(SUMMARY).json()["failed"] == 1

    second = run_entry(client)

    # Mesmo arquivo, mesmo tamanho e mtime: a falta do hash de conteúdo o traz de volta à fila.
    assert (second["done"], second["total"]) == (0, 1)
    with state(client).session() as session:
        item = session.query(InventoryItem).one()
        assert item.content_hash is not None
        assert item.failure_reason is None


def test_rows_registered_before_the_content_hash_existed_are_pending(
    make_client, work: Workspace
) -> None:
    work.put("a.jpg", encode(scene(6, (300, 200))))
    client = make_client()
    run_entry(client)
    with state(client).session() as session:
        session.query(InventoryItem).update(
            {"content_hash": None, "phash": None, "width": None, "height": None}
        )
        session.commit()

    second = run_entry(client)

    assert (second["done"], second["total"]) == (0, 1)
    with state(client).session() as session:
        item = session.query(InventoryItem).one()
        assert (item.content_hash is not None, item.phash is not None) == (True, True)
        assert (item.width, item.height) == (300, 200)


def test_a_missing_item_is_left_out_of_the_marks(make_client, work: Workspace) -> None:
    content = encode(scene(7, (300, 200)))
    work.put("a.jpg", content)
    gone = work.put("b.jpg", content)
    client = make_client()
    run_entry(client)
    assert set(marks_of(client)) == {"b.jpg"}

    gone.unlink()
    run_entry(client)

    assert marks_of(client) == {}
    assert client.get(SUMMARY).json()["duplicates"]["new"] == 1


def test_the_marks_are_recalculated_from_scratch_each_round(make_client, work: Workspace) -> None:
    content = encode(scene(8, (300, 200)))
    work.put("a.jpg", content)
    work.put("b.jpg", content)
    client = make_client()
    run_entry(client)
    assert set(marks_of(client)) == {"b.jpg"}

    # a.jpg some e entra uma c.jpg igual: b vira o original e c é a marcada.
    (work.inbox / "a.jpg").unlink()
    work.put("c.jpg", content)
    run_entry(client)

    assert marks_of(client) == {"c.jpg": ("b.jpg", "inbox", "exact", 0)}


def test_a_burst_inside_the_phash_limit_is_checked_and_is_not_a_duplicate(
    make_client, work: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    work.put("a.jpg", encode(scene(9), quality=95))
    work.put("b.jpg", encode(scene(9, shift=(0.03, 0.02), brightness=1.04, take=1), quality=95))
    checked: list[bool] = []
    original = ThumbnailComparer.confirms

    def spy(self: ThumbnailComparer, first: Path | None, second: Path | None) -> bool:
        checked.append(original(self, first, second))
        return checked[-1]

    monkeypatch.setattr(ThumbnailComparer, "confirms", spy)
    client = make_client()
    run_entry(client)
    # O pHash dessas duas passa do limite padrão: não há candidato para conferir.
    assert (marks_of(client), checked) == ({}, [])

    work.configure(limit=20)
    run_entry(client)

    # Com o limite largo o par vira candidato, e a conferência o reprova.
    assert (marks_of(client), checked) == ({}, [False])


# --- as fases e a parada --------------------------------------------------------------------


def test_the_job_reports_each_phase_while_it_runs(
    make_client, work: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    work.add_to_library("a.jpg", encode(scene(1, (200, 100))))
    work.put("b.jpg", encode(scene(2, (200, 100))))
    seen: list[str | None] = []
    holder: dict[str, TestClient] = {}

    def wrap(module: object, name: str) -> None:
        original = getattr(module, name)

        def spy(*args: object, **kwargs: object) -> object:
            seen.append(holder["client"].get("/api/jobs/current").json()["phase"])
            return original(*args, **kwargs)

        monkeypatch.setattr(module, name, spy)

    wrap(service, "process_file")
    wrap(library, "process_library_file")
    wrap(service, "refresh_groups")
    client = make_client()
    holder["client"] = client

    started = run_entry(client)

    assert started["phase"] == PHASES[0]
    assert seen == PHASES
    # O trabalho termina na última fase, com o contador dela completo.
    job = last_job(client)
    assert (job.status, job.phase, job.done, job.total) == ("done", PHASES[2], 1, 1)
    assert client.get("/api/jobs/current").json() is None


def test_without_the_digikam_the_library_phase_is_skipped_and_the_summary_says_so(
    make_client, work: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    work.configure(digikam=False)
    content = encode(scene(1, (200, 100)))
    work.put("a.jpg", content)
    work.put("b.jpg", content)
    phases: list[str | None] = []
    original = service.refresh_groups
    holder: dict[str, TestClient] = {}

    def spy(*args, **kwargs) -> None:  # type: ignore[no-untyped-def]
        phases.append(last_job(holder["client"]).phase)
        original(*args, **kwargs)

    monkeypatch.setattr(service, "refresh_groups", spy)
    client = make_client()
    holder["client"] = client

    run_entry(client)

    assert phases == [PHASES[2]]
    assert marks_of(client) == {"b.jpg": ("a.jpg", "inbox", "exact", 0)}
    assert client.get(SUMMARY).json()["duplicates"]["library_compared"] is False
    with state(client).session() as session:
        assert session.query(LibraryHash).count() == 0
        assert session.query(DuplicateRound).one().library_compared is False


def test_a_digikam_database_that_cannot_be_read_fails_the_job_with_the_message(
    make_client, work: Workspace
) -> None:
    work.put("a.jpg", encode(scene(1, (200, 100))))
    work.database.unlink()
    client = make_client()

    run_entry(client)

    job = last_job(client)
    assert job.status == "failed"
    assert "banco do digiKam" in (job.error or "")
    # O inventário da fase 1 ficou gravado, e as marcas não existem.
    with state(client).session() as session:
        assert session.query(InventoryItem).count() == 1
    assert client.get(SUMMARY).json()["duplicates"] is None


def test_stopping_during_the_inventory_phase_keeps_the_marks_of_the_previous_round(
    make_client, work: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = encode(scene(1, (200, 100)))
    work.put("a.jpg", content)
    work.put("b.jpg", content)
    client = make_client()
    run_entry(client)
    before = marks_of(client)
    assert before == {"b.jpg": ("a.jpg", "inbox", "exact", 0)}
    # Chegam duas fotos novas, e a parada vem depois da primeira.
    work.put("c.jpg", encode(scene(2, (200, 100))))
    work.put("d.jpg", encode(scene(3, (200, 100))))
    original = service.process_file
    calls: list[str] = []

    def stopping(database: StateDatabase, pending: service.PendingFile) -> None:
        calls.append(pending.file.path)
        original(database, pending)
        client.post("/api/jobs/stop", headers=ORIGIN)

    monkeypatch.setattr(service, "process_file", stopping)

    run_entry(client)

    assert len(calls) == 1
    assert last_job(client).status == "stopped"
    assert marks_of(client) == before


def test_stopping_during_the_library_phase_keeps_the_marks_and_resuming_finishes_it(
    make_client, work: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = encode(scene(1, (200, 100)))
    work.put("a.jpg", content)
    work.put("b.jpg", content)
    client = make_client()
    run_entry(client)
    before = marks_of(client)
    work.add_to_library("x.jpg", encode(scene(2, (200, 100))))
    work.add_to_library("y.jpg", encode(scene(3, (200, 100))))
    original = library.process_library_file
    calls: list[str] = []

    def stopping(database: StateDatabase, file: SourceFile) -> None:
        calls.append(file.path)
        original(database, file)
        client.post("/api/jobs/stop", headers=ORIGIN)

    monkeypatch.setattr(library, "process_library_file", stopping)

    run_entry(client)

    job = last_job(client)
    assert (len(calls), job.status, job.phase) == (1, "stopped", PHASES[1])
    assert (job.done, job.total) == (1, 2)
    assert marks_of(client) == before

    monkeypatch.setattr(library, "process_library_file", original)
    run_entry(client)

    assert last_job(client).status == "done"
    assert set(cached_names(client)) == {"x.jpg", "y.jpg"}


# --- o cache da Biblioteca ------------------------------------------------------------------


class LibraryCalls:
    """Conta os arquivos da Biblioteca que a fase calculou de fato."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.names: list[str] = []
        original = library.process_library_file

        def counting(database: StateDatabase, file: SourceFile) -> None:
            self.names.append(Path(file.path).name)
            original(database, file)

        monkeypatch.setattr(library, "process_library_file", counting)


def cached_names(client: TestClient) -> dict[str, LibraryHash]:
    with state(client).session() as session:
        return {Path(row.path).name: row for row in session.query(LibraryHash)}


def test_the_library_cache_skips_what_did_not_change_and_redoes_what_changed(
    make_client, work: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    work.add_to_library("fica.jpg", encode(scene(1, (200, 100))))
    work.add_to_library("muda.jpg", encode(scene(2, (200, 100))))
    calls = LibraryCalls(monkeypatch)
    client = make_client()

    run_entry(client)
    first = cached_names(client)
    run_entry(client)

    assert sorted(calls.names) == ["fica.jpg", "muda.jpg"]
    assert all(row.content_hash for row in first.values())

    calls.names.clear()
    (work.library / "muda.jpg").write_bytes(encode(scene(3, (300, 100))))
    run_entry(client)

    assert calls.names == ["muda.jpg"]
    changed = cached_names(client)["muda.jpg"]
    assert changed.content_hash != first["muda.jpg"].content_hash
    assert (changed.width, changed.height) == (300, 100)


def test_a_cached_photo_without_its_thumbnail_goes_back_to_the_queue(
    make_client, work: Workspace
) -> None:
    work.add_to_library("a.jpg", encode(scene(1, (200, 100))))
    work.add_to_library("quebrada.jpg", b"isto nao e uma imagem")
    client = make_client()
    run_entry(client)

    def pending() -> list[str]:
        with state(client).session() as session:
            listing = library.list_library_files(work.database)
            return [Path(file.path).name for file in library.plan_library(session, listing)]

    # Com a miniatura no disco, a foto lida fica de fora; a que não abriu nunca teve miniatura.
    assert pending() == []
    with state(client).session() as session:
        thumbnail = library_thumbnail(
            session.query(LibraryHash).filter_by(failure_reason=None).one()
        )
    thumbnail.unlink()

    assert pending() == ["a.jpg"]

    run_entry(client)

    assert thumbnail.is_file()
    assert pending() == []


def test_the_cache_row_is_deleted_when_the_path_leaves_the_library(
    make_client, work: Workspace
) -> None:
    work.add_to_library("fica.jpg", encode(scene(1, (200, 100))))
    leaving = work.add_to_library("sai.jpg", encode(scene(2, (200, 100))))
    client = make_client()
    run_entry(client)
    assert set(cached_names(client)) == {"fica.jpg", "sai.jpg"}

    work.drop_from_library(leaving)
    run_entry(client)

    assert set(cached_names(client)) == {"fica.jpg"}


def test_a_library_file_missing_from_the_disk_is_skipped_and_never_compared(
    make_client, work: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = encode(scene(1, (200, 100)))
    work.add_to_library("existe.jpg", encode(scene(2, (200, 100))))
    work.add_to_library("sumiu.jpg", content, on_disk=False)
    work.put("a.jpg", content)
    calls = LibraryCalls(monkeypatch)
    client = make_client()

    run_entry(client)

    assert calls.names == ["existe.jpg"]
    assert set(cached_names(client)) == {"existe.jpg"}
    assert marks_of(client) == {}


def test_a_cached_file_that_left_the_disk_stops_being_compared(
    make_client, work: Workspace
) -> None:
    content = encode(scene(1, (200, 100)))
    work.add_to_library("original.jpg", content)
    work.put("a.jpg", content)
    client = make_client()
    run_entry(client)
    assert marks_of(client) == {"a.jpg": ("original.jpg", "library", "exact", 0)}

    (work.library / "original.jpg").unlink()
    run_entry(client)

    assert marks_of(client) == {}
    # A linha do cache continua: o arquivo ainda está no banco do digiKam.
    assert "original.jpg" in cached_names(client)


def test_a_library_file_that_does_not_open_stays_in_the_cache_with_the_reason(
    make_client, work: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    work.add_to_library("quebrada.jpg", b"isto nao e uma imagem")
    work.add_to_library("boa.jpg", encode(scene(1, (200, 100))))
    work.put("a.jpg", b"isto nao e uma imagem")
    calls = LibraryCalls(monkeypatch)
    client = make_client()

    run_entry(client)
    run_entry(client)

    broken = cached_names(client)["quebrada.jpg"]
    assert "abrir" in (broken.failure_reason or "")
    assert (broken.content_hash, broken.phash) == (None, None)
    # Sem mudança de tamanho ou mtime, a falha não volta à fila.
    assert sorted(calls.names) == ["boa.jpg", "quebrada.jpg"]
    assert marks_of(client) == {}


def test_a_library_video_that_waited_for_ffmpeg_is_retried(
    make_client, work: Workspace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    work.add_to_library("filme.mp4", make_video(tmp_path / "base.mp4").read_bytes(), category=2)
    client = make_client()
    with monkeypatch.context() as without:
        without.setattr(tools.shutil, "which", lambda name: None)
        run_entry(client)
    assert cached_names(client)["filme.mp4"].failure_reason == ffmpeg.FFMPEG_MISSING_REASON

    run_entry(client)

    row = cached_names(client)["filme.mp4"]
    assert (row.content_hash is not None, row.failure_reason) == (True, None)


def test_the_cache_keeps_the_path_of_the_file(make_client, work: Workspace) -> None:
    work.add_to_library("a.jpg", encode(scene(1, (200, 100))))
    client = make_client()

    run_entry(client)

    with state(client).session() as session:
        assert session.query(LibraryHash.path).scalar() == os.path.normpath(work.library / "a.jpg")


def test_the_run_never_changes_the_inbox_or_the_library(make_client, work: Workspace) -> None:
    content = encode(scene(1, (200, 100)))
    work.add_to_library("original.jpg", content)
    work.put("copia.jpg", content)
    folders = (work.inbox, work.library)

    def snapshot() -> dict[Path, tuple[bytes, int]]:
        return {
            path: (path.read_bytes(), path.stat().st_mtime_ns)
            for folder in folders
            for path in folder.iterdir()
        }

    before = snapshot()

    run_entry(make_client())

    assert snapshot() == before


# --- a prévia de 1600 px de cada mídia do grupo ----------------------------------------------


def preview_urls(client: TestClient) -> dict[str, str]:
    """A URL da prévia de cada mídia dos grupos: a entrada pelo item, a Biblioteca pelo caminho."""
    with state(client).session() as session:
        return {
            Path(member.path).name: f"/api/inventory/items/{member.item_id}/preview"
            if member.item_id is not None
            else f"/api/duplicates/library/preview?path={quote(member.path)}"
            for member in session.query(DuplicateMember)
        }


def test_the_member_preview_serves_a_resized_image_of_the_inbox_and_of_the_library_member(
    make_client, work: Workspace
) -> None:
    base = scene(2, (2400, 1800))
    in_library = encode(base, quality=95)
    in_inbox = encode(base, quality=90)
    work.add_to_library("original.jpg", in_library)
    work.put("copia.jpg", in_inbox)
    client = make_client()
    run_entry(client)
    urls = preview_urls(client)

    for name, original in (("copia.jpg", in_inbox), ("original.jpg", in_library)):
        response = client.get(urls[name])

        assert response.status_code == 200
        assert response.headers["content-type"] == "image/webp"
        with Image.open(io.BytesIO(response.content)) as image:
            assert max(image.size) == 1600
        assert response.content != original
        assert client.get(urls[name]).content == response.content
    assert (work.inbox / "copia.jpg").read_bytes() == in_inbox
    assert (work.library / "original.jpg").read_bytes() == in_library


def test_the_preview_of_an_unknown_media_is_404(make_client, work: Workspace) -> None:
    client = make_client()
    run_entry(client)

    assert client.get("/api/inventory/items/99999/preview").status_code == 404
    path = quote(str(work.library / "fora.jpg"))
    assert client.get(f"/api/duplicates/library/preview?path={path}").status_code == 404
    assert client.get(f"/api/duplicates/library/thumbnail?path={path}").status_code == 404
