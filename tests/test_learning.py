"""O índice que aprende com a Revisão (D13): a foto aprovada vira referência das próximas, e só
ela."""

import shutil
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.config import ClassificationConfig, load_config, save_config
from backend.digikam.db import MediaItem, read_library
from backend.evaluation.models import EvalGroup
from backend.evaluation.sampling import approved_positions
from backend.evaluation.service import EvalSource, create_run, make_work
from backend.inventory.models import InventoryItem
from backend.jobs import JobContext, JobRunner
from backend.llm import NONE_OF_THESE
from backend.review.service import ReviewTarget, approve, change_tags
from backend.similarity.index import excluded_tags, save_excluded_tags, update_index
from backend.similarity.learning import ItemEmbedding, save_item_vectors
from backend.similarity.models import ItemVector, PhotoVector
from backend.state import StateDatabase
from helpers import FakeEmbedder, FakeEmbedderLoader, image_bytes, start_job
from test_apply import TAKEN_AT, last_run, library_of, make_review, set_taken_at, undo
from test_apply_library import apply_now
from test_classification_batch import (
    NATAL,
    Inbox,
    database_of,
    library_photos,
    reply,
    sent_text,
    start,
    wait_for_job,
)
from test_evaluation_routes import (
    COMIDA,
    NATAL_PATH,
    RUNS,
    Collection,
    groups_of,
    items_of,
    text_of,
)
from test_evaluation_routes import NATAL as NATAL_TAG_ID
from test_review import NATAL as NATAL_TAG
from test_review import PRAIA, SERRA, Review, complement_group, make_inbox

SEED_PATH = "biblioteca/semente.jpg"
PESSOA = "Pessoas/Fulano"
NOVA = "Evento/Aniversário/Fulano"


def seed_library(database: StateDatabase) -> None:
    """Uma foto da Biblioteca no índice, e o conjunto de tags da árvore que o modelo não sugere
    (uma pessoa) como a atualização do índice o grava."""
    with database.session() as session:
        save_excluded_tags(session, {PESSOA})
        session.add(
            PhotoVector(
                path=SEED_PATH,
                size=1,
                mtime_ns=1,
                model=FakeEmbedder.model_name,
                vector=np.ones(3, dtype=np.float32).tobytes(),
                tags=[PRAIA, SERRA],
                origin="library",
            )
        )
        session.commit()


@pytest.fixture
def review(client: TestClient, app_dirs: Path) -> Review:
    review = Review(client, make_inbox(app_dirs))
    seed_library(review.database)
    return review


@pytest.fixture
def inbox(app_dirs: Path) -> Inbox:
    inbox = Inbox(app_dirs)
    inbox.save_config()
    return inbox


def keep_vector(review: Review, item_id: int) -> None:
    """Guarda o vetor que a classificação teria calculado para a mídia da entrada."""
    with review.database.session() as session:
        item = session.get(InventoryItem, item_id)
        assert item is not None
        vector = FakeEmbedder().embed(Path(item.path))
        save_item_vectors(
            session,
            FakeEmbedder.model_name,
            [ItemEmbedding(item.id, item.size, item.mtime_ns, vector)],
        )
        session.commit()


def photo_with_vector(review: Review, name: str, tags: list[str] | None = None) -> int:
    item_id = review.photo(name, tags=tags if tags is not None else [PRAIA])
    keep_vector(review, item_id)
    return item_id


def rows_of(database: StateDatabase) -> dict[str, PhotoVector]:
    """As linhas do índice, sem a foto da Biblioteca que o teste semeou."""
    with database.session() as session:
        return {
            row.path: row
            for row in session.scalars(select(PhotoVector).where(PhotoVector.path != SEED_PATH))
        }


# --- a Revisão alimenta o índice --------------------------------------------------------------


def test_approving_puts_the_photo_in_the_index_with_the_approved_tags(review: Review) -> None:
    item = photo_with_vector(review, "a.jpg")
    path = str(review.inbox.folder / "a.jpg")

    assert rows_of(review.database) == {}
    review.act("approve", review.ids(item))

    (row,) = rows_of(review.database).values()
    assert (row.path, row.origin, row.item_id, row.tags) == (path, "review", item, [PRAIA])
    assert row.model == FakeEmbedder.model_name


def test_a_tag_the_tree_knows_and_the_model_does_not_suggest_stays_out_of_the_row(
    review: Review,
) -> None:
    mixed = photo_with_vector(review, "a.jpg", [PRAIA, PESSOA])
    only_person = photo_with_vector(review, "b.jpg", [PESSOA])

    review.act("approve", review.ids(mixed, only_person))

    (row,) = rows_of(review.database).values()
    assert (row.item_id, row.tags) == (mixed, [PRAIA])


def test_a_new_tag_made_by_the_complement_enters_the_row(review: Review) -> None:
    key, items = complement_group(review)
    for item in items:
        keep_vector(review, item)

    review.act("approve", {"group": key}, new_tag_name="Ana")

    assert {row.item_id: row.tags for row in rows_of(review.database).values()} == {
        item: [f"{NATAL_TAG}/Ana"] for item in items
    }


def test_the_new_tag_of_the_group_enters_together_with_the_suggestible_one(review: Review) -> None:
    item = photo_with_vector(review, "a.jpg", [PRAIA])
    with review.database.session() as session:
        change_tags(session, ReviewTarget(item_ids=[item]), "add", [NOVA])

    review.act("approve", review.ids(item))

    (row,) = rows_of(review.database).values()
    assert row.tags == [PRAIA, NOVA]


def test_without_a_stored_set_every_approved_tag_enters(review: Review) -> None:
    with review.database.session() as session:
        save_excluded_tags(session, set())
        session.commit()
    item = photo_with_vector(review, "a.jpg", [PESSOA])

    review.act("approve", review.ids(item))

    (row,) = rows_of(review.database).values()
    assert row.tags == [PESSOA]


def test_updating_the_index_stores_the_tags_the_model_does_not_suggest(
    database: StateDatabase,
) -> None:
    run_update(database, FakeEmbedder(), [], {PESSOA, "Interno/Marca"})
    run_update(database, FakeEmbedder(), [], {PESSOA})

    with database.session() as session:
        assert excluded_tags(session) == {PESSOA}


def test_the_suggestion_nobody_reviewed_never_enters_the_index(review: Review) -> None:
    photo_with_vector(review, "a.jpg")

    assert rows_of(review.database) == {}


def test_approving_a_whole_group_puts_each_photo_in(review: Review) -> None:
    first = review.photo("a.jpg", status=None)
    second = review.photo("b.jpg", status=None)
    key = review.answer_group([first, second], tag=PRAIA)
    keep_vector(review, first)
    keep_vector(review, second)

    review.act("approve", {"group": key, "filter": "pending"})

    assert {row.item_id for row in rows_of(review.database).values()} == {first, second}


@pytest.mark.parametrize("action", ["reject", "revert"])
def test_rejecting_or_reverting_takes_the_photo_out(review: Review, action: str) -> None:
    item = photo_with_vector(review, "a.jpg")
    review.act("approve", review.ids(item))
    assert len(rows_of(review.database)) == 1

    review.act(action, review.ids(item))

    assert rows_of(review.database) == {}


def test_changing_the_tags_of_an_approved_photo_takes_it_out_until_it_is_approved_again(
    review: Review,
) -> None:
    item = photo_with_vector(review, "a.jpg")
    review.act("approve", review.ids(item))

    review.tags("replace", review.ids(item), [SERRA])
    assert rows_of(review.database) == {}

    review.act("approve", review.ids(item))
    (row,) = rows_of(review.database).values()
    assert row.tags == [SERRA]


def test_the_alternative_tag_of_the_group_is_what_enters(review: Review) -> None:
    first = review.photo("a.jpg", status=None)
    key = review.answer_group([first], tag=PRAIA)
    keep_vector(review, first)

    review.tags("replace", {"group": key, "filter": "pending"}, [SERRA])
    review.act("approve", review.ids(first))

    (row,) = rows_of(review.database).values()
    assert row.tags == [SERRA]


def test_a_photo_approved_without_a_stored_vector_does_not_enter_and_raises_nothing(
    review: Review,
) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])

    result = review.act("approve", review.ids(item))

    assert result["changed"] == 1
    assert rows_of(review.database) == {}


def test_a_vector_of_a_file_that_changed_afterwards_does_not_enter(review: Review) -> None:
    item = photo_with_vector(review, "a.jpg")
    with review.database.session() as session:
        row = session.get(InventoryItem, item)
        assert row is not None
        row.mtime_ns = 99
        session.commit()

    review.act("approve", review.ids(item))

    assert rows_of(review.database) == {}


def test_a_vector_of_another_model_does_not_enter(review: Review) -> None:
    item = photo_with_vector(review, "a.jpg")
    with review.database.session() as session:
        stored = session.query(ItemVector).filter(ItemVector.item_id == item).one()
        stored.model = "outro-modelo"
        session.commit()

    review.act("approve", review.ids(item))

    assert rows_of(review.database) == {}


def test_an_approved_video_with_a_vector_does_not_enter(review: Review) -> None:
    item = photo_with_vector(review, "a.jpg")
    with review.database.session() as session:
        row = session.get(InventoryItem, item)
        assert row is not None
        row.kind = "video"
        session.commit()

    review.act("approve", review.ids(item))

    assert rows_of(review.database) == {}


# --- o índice da Biblioteca e o da Revisão convivem -------------------------------------------


@pytest.fixture
def database(app_dirs: Path):
    state = StateDatabase()
    state.open()
    yield state
    state.close()


def run_update(
    database: StateDatabase,
    embedder: FakeEmbedder,
    photos: list[MediaItem],
    excluded: set[str] | None = None,
) -> None:
    runner = JobRunner(database)

    def work(context: JobContext) -> None:
        update_index(database, context, embedder, photos, {PRAIA}, excluded or ())

    start_job(runner, "classification", 1, done=0, total=1, work=work)
    runner.wait(10)


def test_updating_the_index_keeps_the_review_rows_and_drops_the_ones_whose_file_is_gone(
    tmp_path: Path, database: StateDatabase
) -> None:
    present, absent = tmp_path / "a.jpg", tmp_path / "b.jpg"
    present.write_bytes(b"x")
    with database.session() as session:
        for path in (present, absent):
            session.add(
                PhotoVector(
                    path=str(path),
                    size=1,
                    mtime_ns=1,
                    model=FakeEmbedder.model_name,
                    vector=np.ones(3, dtype=np.float32).tobytes(),
                    tags=[PRAIA],
                    origin="review",
                )
            )
        session.commit()

    run_update(database, FakeEmbedder(), [])

    assert list(rows_of(database)) == [str(present)]


@pytest.mark.skipif(shutil.which("exiftool") is None, reason="sem exiftool")
def test_the_applied_photo_follows_to_the_library_and_the_next_update_keeps_one_row(
    client: TestClient, app_dirs: Path
) -> None:
    review = make_review(client, app_dirs)
    seed_library(review.database)
    item = review.photo("a.jpg", tags=[PRAIA])
    set_taken_at(review, item, TAKEN_AT)
    with review.database.session() as session:
        row = session.get(InventoryItem, item)
        assert row is not None
        stat = Path(row.path).stat()
        row.size, row.mtime_ns = stat.st_size, stat.st_mtime_ns
        session.commit()
    keep_vector(review, item)
    review.act("approve", review.ids(item))
    (before,) = rows_of(review.database).values()

    apply_now(client)

    destination = str(library_of(review, "a.jpg"))
    (moved,) = rows_of(review.database).values()
    assert (moved.path, moved.origin, moved.item_id, moved.tags) == (
        destination,
        "review",
        item,
        [PRAIA],
    )
    assert moved.vector == before.vector

    # O digiKam passa a listar a mídia na Biblioteca: o scan seguinte reconhece o mesmo arquivo.
    embedder = FakeEmbedder()
    listed = MediaItem(id=1, kind="photo", path=Path(destination), tags=(PRAIA,), taken_at=TAKEN_AT)
    run_update(review.database, embedder, [listed])

    assert embedder.embedded == []
    (kept,) = rows_of(review.database).values()
    assert (kept.path, kept.origin, kept.item_id) == (destination, "library", None)
    assert kept.vector == before.vector


@pytest.mark.skipif(shutil.which("exiftool") is None, reason="sem exiftool")
def test_the_undo_of_the_apply_brings_the_approved_photo_back_to_the_index_at_the_inbox(
    client: TestClient, app_dirs: Path
) -> None:
    review = make_review(client, app_dirs)
    seed_library(review.database)
    item = review.photo("a.jpg", tags=[PRAIA])
    set_taken_at(review, item, TAKEN_AT)
    keep_vector(review, item)
    review.act("approve", review.ids(item))
    apply_now(client)

    undo(client, last_run(client)["id"])

    (row,) = rows_of(review.database).values()
    assert row.path == str(review.inbox.folder / "a.jpg")
    assert row.origin == "review"


# --- o lote usa as aprovações -----------------------------------------------------------------


def library_with_praia(inbox: Inbox) -> None:
    """A Biblioteca de Natal de `library_photos` e uma foto de Praia: a tag existe no índice."""
    library_photos(inbox, 3)
    inbox.add_to_library(4, "2022-12-24T11:00:00.000")
    (inbox.folder.parent / "Biblioteca" / f"b{inbox._library_images}.jpg").write_bytes(
        image_bytes((80, 60))
    )


def approve_item(database: StateDatabase, name: str, *, add_tag: str | None = None) -> None:
    """A aprovação feita na Revisão, pelo nome do arquivo, com a tag que o usuário acrescentou."""
    with database.session() as session:
        ids = list(
            session.scalars(select(InventoryItem.id).where(InventoryItem.path.like(f"%{name}")))
        )
        target = ReviewTarget(item_ids=ids)
        if add_tag is not None:
            change_tags(session, target, "add", [add_tag])
        approve(session, target)


def test_the_next_group_of_the_same_batch_gets_the_approved_tag_as_a_candidate(
    make_client, inbox: Inbox
) -> None:
    library_with_praia(inbox)
    holder: dict[str, TestClient] = {}
    texts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        texts.append(sent_text(request))
        # A Revisão aprova o primeiro grupo enquanto o segundo está no modelo.
        if len(texts) == 2:
            approve_item(database_of(holder["client"]), "a.jpg")
        return reply(PRAIA)

    client = make_client(handler, embedder_loader=FakeEmbedderLoader())
    holder["client"] = client
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        inbox.add(database_of(client), name)

    start(client)
    wait_for_job(client)

    assert len(texts) == 3
    # A Biblioteca tem 3 fotos de Natal e 1 de Praia; a aprovada é a segunda de Praia.
    assert "- Lugar/Praia: 1 de 4 fotos parecidas têm esta tag" in texts[1]
    assert "- Lugar/Praia: 2 de 5 fotos parecidas têm esta tag" in texts[2]


def test_the_next_group_gets_the_new_tag_made_in_the_review_as_a_candidate(
    make_client, inbox: Inbox
) -> None:
    library_with_praia(inbox)
    holder: dict[str, TestClient] = {}
    texts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        texts.append(sent_text(request))
        # A Revisão aprova o primeiro grupo, com uma tag que nenhuma foto da Biblioteca tem.
        if len(texts) == 2:
            approve_item(database_of(holder["client"]), "a.jpg", add_tag=NOVA)
        return reply(PRAIA)

    client = make_client(handler, embedder_loader=FakeEmbedderLoader())
    holder["client"] = client
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        inbox.add(database_of(client), name)

    start(client)
    wait_for_job(client)

    assert len(texts) == 3
    assert f"- {NOVA}:" not in texts[1]
    assert f"- {NOVA}: 1 de 5 fotos parecidas têm esta tag" in texts[2]


def test_the_next_batch_starts_with_the_approved_photos_in_the_index(
    make_client, inbox: Inbox
) -> None:
    library_with_praia(inbox)
    texts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        texts.append(sent_text(request))
        return reply(PRAIA)

    embedder = FakeEmbedder()
    client = make_client(handler, embedder_loader=FakeEmbedderLoader(embedder))
    database = database_of(client)
    inbox.add(database, "a.jpg")
    start(client)
    wait_for_job(client)
    approve_item(database, "a.jpg")
    embedder.embedded.clear()
    inbox.add(database, "b.jpg")

    start(client)
    wait_for_job(client)

    assert "- Lugar/Praia: 2 de 5 fotos parecidas têm esta tag" in texts[-1]
    # O vetor da foto aprovada vem guardado: a Biblioteca não é recalculada e só a mídia nova é.
    assert [Path(str(source)).name for source in embedder.embedded] == ["b.jpg"]


def test_a_suggestion_nobody_approved_is_not_a_reference_for_the_next_group(
    make_client, inbox: Inbox
) -> None:
    library_with_praia(inbox)
    texts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        texts.append(sent_text(request))
        return reply(PRAIA)

    client = make_client(handler, embedder_loader=FakeEmbedderLoader())
    for name in ("a.jpg", "b.jpg"):
        inbox.add(database_of(client), name)

    start(client)
    wait_for_job(client)

    assert all("- Lugar/Praia: 1 de 4 fotos" in text for text in texts)


def test_the_approved_event_enters_the_calendar_of_the_next_group(
    make_client, inbox: Inbox
) -> None:
    config = load_config()
    config.classification = ClassificationConfig(events_branch="Evento")
    save_config(config)
    holder: dict[str, TestClient] = {}
    texts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        texts.append(sent_text(request))
        if len(texts) == 2:
            approve_item(database_of(holder["client"]), "a.jpg")
        return reply(NATAL)

    client = make_client(handler)
    holder["client"] = client
    database = database_of(client)
    inbox.add(database, "a.jpg", taken_at=datetime(2023, 6, 5, 10, 0))
    inbox.add(database, "b.jpg", taken_at=datetime(2023, 12, 1, 10, 0))
    inbox.add(database, "c.jpg", taken_at=datetime(2024, 6, 3, 10, 0))

    start(client)
    wait_for_job(client)

    assert "perto desta data em 2023" not in texts[1]
    assert "- Evento/Natal: perto desta data em 2023" in texts[2]


def test_the_review_summary_counts_the_groups_that_need_attention(review: Review) -> None:
    quiet = review.photo("a.jpg")
    flagged = review.photo("b.jpg")
    review.answer_group([flagged], attention="As fotos parecidas apontam para Lugar/Praia")
    review.act("approve", review.ids(quiet))

    assert review.client.get("/api/review/summary").json()["attention_groups"] == 1
    plain = review.client.get("/api/review/groups", params={"filter": "pending"}).json()
    flagged_only = review.client.get(
        "/api/review/groups", params={"filter": "pending", "attention_only": True}
    ).json()
    assert len(plain["groups"]) == 1
    assert [group["key"] for group in flagged_only["groups"]] == [review.key(flagged)]

    review.act("approve", review.ids(flagged))
    assert review.client.get("/api/review/summary").json()["attention_groups"] == 0


# --- a simulação de aprovações na medição de acerto ------------------------------------------


def test_the_approved_positions_are_the_first_half_in_time_order() -> None:
    starts = [datetime(2024, 3, day) for day in (9, 1, 5, 13)] + [None]

    assert approved_positions(starts) == {1, 2}
    assert approved_positions([None]) == set()


def simulation_collection(collection: Collection) -> None:
    """Quatro grupos, cada um num dia: Natal, Comida, Natal, Comida. A primeira metade (2023) é a
    que a simulação aprova; a segunda (2024) é a medida."""
    collection.save_config(events_branch="Evento")
    days = [datetime(2023, 3, 8, 10), datetime(2023, 9, 20, 10)]
    days += [datetime(2024, 3, 9, 10), datetime(2024, 9, 18, 10)]
    for number, (tag, day) in enumerate(zip((NATAL_TAG_ID, COMIDA) * 2, days, strict=True)):
        collection.add(f"g{number}.jpg", tag, at=day)


def create_round(client: TestClient, collection: Collection, *, simulate: bool) -> int:
    library = read_library(collection.database, drives=dict)
    with database_of(client).session() as session:
        return create_run(
            session, load_config(), library, 100, model="m", seed=5, simulate_approvals=simulate
        ).id


def work_round(
    client: TestClient,
    collection: Collection,
    run_id: int,
    answer: Callable[[httpx.Request], httpx.Response],
) -> None:
    start_job(
        client.app.state.jobs,  # type: ignore[attr-defined]
        "evaluation",
        run_id,
        done=0,
        total=len(items_of(client, run_id)),
        work=make_work(
            database_of(client),
            run_id,
            timeout=5,
            transport=httpx.MockTransport(answer),
            source=EvalSource(FakeEmbedderLoader(), read_library(collection.database, drives=dict)),
        ),
    )
    wait_for_job(client)


@pytest.fixture
def collection(app_dirs: Path) -> Collection:
    collection = Collection(app_dirs)
    collection.anchor(NATAL_TAG_ID, COMIDA)
    collection.save_config()
    return collection


def report_of(client: TestClient, run_id: int) -> dict:
    return client.get(f"{RUNS}/{run_id}").json()["report"]


def with_similar_photos(request: httpx.Request) -> bool:
    return "fotos parecidas" in text_of(request)


def only_with_similar_photos(request: httpx.Request) -> httpx.Response:
    """O modelo que só acerta quando as fotos parecidas aparecem no pedido."""
    return reply(NATAL_PATH if with_similar_photos(request) else NONE_OF_THESE)


@pytest.fixture
def simulated(make_client, collection: Collection) -> TestClient:
    simulation_collection(collection)
    return make_client(only_with_similar_photos, embedder_loader=FakeEmbedderLoader())


def test_the_simulation_approves_the_first_half_and_measures_the_other_twice(
    simulated: TestClient, collection: Collection
) -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return only_with_similar_photos(request)

    run_id = create_round(simulated, collection, simulate=True)
    work_round(simulated, collection, run_id, handler)

    groups = sorted(groups_of(simulated, run_id), key=lambda g: (g.starts_at, g.baseline))
    assert [(g.status, g.baseline) for g in groups] == [
        ("approved", False),
        ("approved", False),
        ("done", False),
        ("done", True),
        ("done", False),
        ("done", True),
    ]
    # Só a metade medida vai ao modelo, uma vez em cada passada.
    assert len(calls) == 4
    report = report_of(simulated, run_id)
    simulation = report["simulation"]
    assert (simulation["approved_groups"], simulation["approved_media"]) == (2, 2)
    assert (simulation["measured_groups"], simulation["compared_groups"]) == (2, 2)
    # Sem as fotos parecidas o modelo não responde nenhuma tag; com a metade aprovada no índice, o
    # Natal vira o candidato e a resposta acerta um dos dois grupos medidos (o de Natal).
    assert simulation["without_approvals"]["exact"] == {"hits": 0, "total": 2}
    assert simulation["with_approvals"]["exact"] == {"hits": 1, "total": 2}
    # O relatório da rodada vale para a passada com as aprovações.
    assert report["levels"] == simulation["with_approvals"]
    assert report["groups"]["total"] == 2
    assert simulated.get(RUNS).json()[0]["simulate_approvals"] is True


def test_each_pass_has_its_own_index_and_calendar(
    simulated: TestClient, collection: Collection
) -> None:
    run_id = create_round(simulated, collection, simulate=True)
    work_round(simulated, collection, run_id, only_with_similar_photos)

    run = simulated.get(RUNS).json()[0]
    # A passada com aprovações tem as 4 fotos do acervo menos as 2 medidas.
    assert run["index_photos"] == 2
    march = [g for g in groups_of(simulated, run_id) if g.starts_at == datetime(2024, 3, 9, 10)]
    with_approvals, without = sorted(march, key=lambda g: g.baseline)
    # O Natal aprovado de 2023 é calendário só da passada com as aprovações.
    assert [(entry["tag"], entry["years"]) for entry in with_approvals.calendar] == [
        (NATAL_PATH, [2023])
    ]
    assert without.calendar == []


def test_a_run_without_the_simulation_has_one_pass_and_no_comparison(
    simulated: TestClient, collection: Collection
) -> None:
    run_id = create_round(simulated, collection, simulate=False)
    work_round(simulated, collection, run_id, only_with_similar_photos)

    groups = groups_of(simulated, run_id)
    assert len(groups) == 4
    assert not any(group.baseline or group.status == "approved" for group in groups)
    assert report_of(simulated, run_id)["simulation"] is None
    assert simulated.get(RUNS).json()[0]["index_photos"] == 4


def test_resuming_in_the_middle_of_the_passes_keeps_the_index_of_each_pass(
    simulated: TestClient, collection: Collection
) -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return only_with_similar_photos(request)

    run_id = create_round(simulated, collection, simulate=True)
    # A parada deixou a passada com aprovações pronta e a outra por fazer.
    with database_of(simulated).session() as session:
        for group in session.scalars(
            select(EvalGroup).where(EvalGroup.run_id == run_id, EvalGroup.baseline.is_(False))
        ):
            if group.status == "pending":
                group.status, group.group_tag = "done", NATAL_PATH
        session.commit()

    work_round(simulated, collection, run_id, handler)

    assert len(calls) == 2
    assert not any(with_similar_photos(call) for call in calls)
    simulation = report_of(simulated, run_id)["simulation"]
    assert simulation["compared_groups"] == 2
    assert simulation["without_approvals"]["exact"] == {"hits": 0, "total": 2}
