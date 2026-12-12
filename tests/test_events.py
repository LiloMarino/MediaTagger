import json
from collections.abc import Callable
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend import llm
from backend.classification.events import Candidate, group_candidates
from backend.classification.models import Event, EventMember
from backend.classification.mosaic import build_mosaic, spread_indexes
from backend.config import EventsConfig, load_config, save_config
from backend.inventory.models import InventoryItem
from backend.inventory.thumbnails import thumbnail_path
from backend.jobs import Job
from backend.state import StateDatabase
from helpers import ORIGIN
from test_classification_batch import (
    FAILURES,
    NATAL,
    RUN,
    SUMMARY,
    Inbox,
    database_of,
    last_job,
    reply,
    start,
    wait_for_job,
)

EVENTS = "/api/classification/events"
GAP = timedelta(hours=3)
DAY_ONE = datetime(2024, 12, 24, 19, 0)
DAY_TWO = datetime(2024, 12, 26, 10, 0)

Handler = Callable[[httpx.Request], httpx.Response]


@pytest.fixture
def inbox(app_dirs: Path) -> Inbox:
    inbox = Inbox(app_dirs)
    inbox.save_config()
    return inbox


def set_events(branch: str | None = "Evento", **fields: float) -> None:
    config = load_config()
    config.events = EventsConfig(branch=branch, **fields)  # type: ignore[arg-type]
    save_config(config)


def add_photo(
    inbox: Inbox,
    database: StateDatabase,
    name: str,
    taken_at: datetime | None,
    *,
    date_source: str | None = "exif",
    thumbnail: bool = True,
) -> int:
    item_id = inbox.add(database, name)
    with database.session() as session:
        item = session.get(InventoryItem, item_id)
        assert item is not None
        item.taken_at = taken_at
        item.date_source = date_source
        session.commit()
    if thumbnail:
        target = thumbnail_path(item_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (40, 30), (item_id * 9 % 256, 50, 90)).save(target, "WEBP")
    return item_id


def add_event_photos(
    inbox: Inbox, database: StateDatabase, start_at: datetime, count: int, prefix: str
) -> list[int]:
    """Fotos a cada 10 minutos: um único evento."""
    return [
        add_photo(inbox, database, f"{prefix}{index}.jpg", start_at + timedelta(minutes=10 * index))
        for index in range(count)
    ]


def event_reply(event_type: str = "Natal", name: str = "") -> httpx.Response:
    content = json.dumps({"tipo": event_type, "nome": name}, ensure_ascii=False)
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def is_event_call(request: httpx.Request) -> bool:
    return llm.EVENT_SCHEMA_NAME in request.content.decode()


def answering(event_answer: Callable[[], httpx.Response] = event_reply) -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        return event_answer() if is_event_call(request) else reply([NATAL])

    return handler


def stored_events(client: TestClient) -> list[Event]:
    with database_of(client).session() as session:
        return list(session.query(Event).order_by(Event.starts_at))


# --- o agrupamento ----------------------------------------------------------------------------


def candidates(*gaps_in_minutes: int) -> list[Candidate]:
    moment = DAY_ONE
    result = [Candidate(1, "h1", moment)]
    for index, gap in enumerate(gaps_in_minutes, start=2):
        moment += timedelta(minutes=gap)
        result.append(Candidate(index, f"h{index}", moment))
    return result


def test_a_gap_exactly_at_the_limit_stays_in_the_same_group() -> None:
    groups = group_candidates(candidates(180, 10, 10, 10), GAP, 5)

    assert [len(group.members) for group in groups] == [5]


def test_a_gap_above_the_limit_opens_another_group() -> None:
    groups = group_candidates(candidates(10, 10, 10, 10, 181, 10, 10, 10, 10), GAP, 5)

    assert [len(group.members) for group in groups] == [5, 5]
    assert groups[0].ends_at == DAY_ONE + timedelta(minutes=40)
    assert groups[1].starts_at == DAY_ONE + timedelta(minutes=40 + 181)


def test_a_group_below_the_minimum_leaves_its_photos_standalone() -> None:
    groups = group_candidates(candidates(10, 10, 10, 400, 10), GAP, 5)

    assert groups == []


def test_the_signature_follows_the_members_and_their_content() -> None:
    base = candidates(10, 10, 10, 10)
    changed = [*base[:-1], Candidate(5, "outro-conteudo", base[-1].taken_at)]

    first = group_candidates(base, GAP, 5)[0].signature
    assert group_candidates(list(reversed(base)), GAP, 5)[0].signature == first
    assert group_candidates(changed, GAP, 5)[0].signature != first


# --- o mosaico --------------------------------------------------------------------------------


def make_thumbnails(folder: Path, count: int) -> list[Path]:
    paths = []
    for index in range(count):
        path = folder / f"{index}.webp"
        Image.new("RGB", (40, 30), (index * 10, 0, 0)).save(path, "WEBP")
        paths.append(path)
    return paths


def test_nine_cells_are_spread_through_the_whole_event() -> None:
    indexes = spread_indexes(20)

    assert len(indexes) == 9
    assert (indexes[0], indexes[-1]) == (0, 19)
    assert indexes == sorted(set(indexes))
    assert spread_indexes(4) == [0, 1, 2, 3]


def test_a_mosaic_of_twenty_photos_is_a_three_by_three_grid(tmp_path: Path) -> None:
    content = build_mosaic(make_thumbnails(tmp_path, 20), 30)

    assert content is not None
    mosaic = Image.open(BytesIO(content))
    assert (mosaic.format, mosaic.size) == ("JPEG", (90, 90))


def test_a_mosaic_of_fewer_photos_uses_all_of_them(tmp_path: Path) -> None:
    content = build_mosaic(make_thumbnails(tmp_path, 5), 30)

    assert content is not None
    assert Image.open(BytesIO(content)).size == (90, 60)


def test_a_missing_thumbnail_is_skipped_and_none_gives_no_mosaic(tmp_path: Path) -> None:
    paths = make_thumbnails(tmp_path, 3)
    paths[1].unlink()

    content = build_mosaic(paths, 30)
    assert content is not None
    assert Image.open(BytesIO(content)).size == (60, 30)
    assert build_mosaic([tmp_path / "nao-existe.webp"], 30) is None
    assert build_mosaic([], 30) is None


# --- a resposta do modelo ---------------------------------------------------------------------


def test_an_answer_with_a_type_from_the_list_ignores_the_name() -> None:
    answer = llm.validate_event_answer('{"tipo": "Natal", "nome": "Ceia"}', ["Natal"])

    assert isinstance(answer, llm.EventSuggestion)
    assert (answer.event_type, answer.name, answer.is_new) == ("Natal", None, False)


def test_a_new_type_carries_the_trimmed_name() -> None:
    answer = llm.validate_event_answer('{"tipo": "novo", "nome": "  Churrasco "}', ["Natal"])

    assert isinstance(answer, llm.EventSuggestion)
    assert (answer.event_type, answer.name, answer.is_new) == (None, "Churrasco", True)


@pytest.mark.parametrize(
    "text",
    [
        '{"tipo": "novo", "nome": "   "}',
        '{"tipo": "novo", "nome": "Festa/Sub"}',
        '{"tipo": "novo", "nome": "' + "x" * 61 + '"}',
        '{"tipo": "Aniversário", "nome": ""}',
        '{"tipo": "novo"}',
        "isto nao e json",
    ],
)
def test_an_invalid_answer_is_a_failure_with_the_raw_text(text: str) -> None:
    answer = llm.validate_event_answer(text, ["Natal"])

    assert isinstance(answer, llm.Failure)
    assert answer.raw_text == text


# --- a fase de eventos ------------------------------------------------------------------------


def test_the_events_phase_runs_after_the_photos_and_stores_each_answer(
    make_client, inbox: Inbox
) -> None:
    client = make_client(answering(lambda: event_reply("novo", "Churrasco")))
    database = database_of(client)
    add_event_photos(inbox, database, DAY_ONE, 5, "a")
    set_events()

    start(client)
    wait_for_job(client)

    job = last_job(client)
    assert (job.status, job.phase, job.done, job.total) == ("done", "Eventos", 0 + 1, 1)
    (event,) = stored_events(client)
    assert (event.status, event.is_new, event.suggested_name) == ("suggestion", True, "Churrasco")
    assert (event.photo_count, event.starts_at, event.event_type) == (5, DAY_ONE, None)
    assert event.model == "um-modelo"
    assert event.answered_at is not None


def test_the_model_gets_the_mosaic_the_interval_and_the_types_of_the_branch(
    make_client, inbox: Inbox
) -> None:
    requests: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if not is_event_call(request):
            return reply([NATAL])
        requests.append(json.loads(request.content))
        return event_reply()

    client = make_client(handler)
    add_event_photos(inbox, database_of(client), DAY_ONE, 5, "a")
    set_events()

    start(client)
    wait_for_job(client)

    (body,) = requests
    text = json.dumps(body, ensure_ascii=False)
    assert "de 24/12/2024 19:00 a 24/12/2024 19:40" in text
    assert '"enum": ["Natal", "novo"]' in text
    assert "data:image/jpeg;base64," in text


def test_the_events_phase_waits_for_the_photo_queue_to_reach_zero(
    make_client, inbox: Inbox
) -> None:
    client = make_client(answering())
    add_event_photos(inbox, database_of(client), DAY_ONE, 5, "a")
    set_events()

    start(client, max_items=2)
    wait_for_job(client)

    job = last_job(client)
    assert (job.status, job.phase) == ("stopped", "Fotos")
    assert stored_events(client) == []

    start(client)
    wait_for_job(client)

    assert (last_job(client).status, last_job(client).phase) == ("done", "Eventos")
    assert len(stored_events(client)) == 1


def test_a_batch_with_an_empty_photo_queue_goes_straight_to_the_events(
    make_client, inbox: Inbox
) -> None:
    client = make_client(answering())
    add_event_photos(inbox, database_of(client), DAY_ONE, 5, "a")
    start(client)
    wait_for_job(client)
    assert client.get(SUMMARY).json()["waiting"] == 0
    assert stored_events(client) == []

    set_events()
    response = start(client)
    wait_for_job(client)

    assert response.status_code == 200
    assert (last_job(client).status, last_job(client).phase) == ("done", "Eventos")
    assert len(stored_events(client)) == 1


def test_a_run_with_no_photo_and_no_event_waiting_is_refused(make_client, inbox: Inbox) -> None:
    client = make_client(answering())
    add_event_photos(inbox, database_of(client), DAY_ONE, 5, "a")
    set_events()
    start(client)
    wait_for_job(client)

    response = start(client)

    assert response.status_code == 200
    assert response.json()["status"] == "done"
    assert response.json()["stop_reason"] == "Nenhuma foto nem evento espera resposta."


def test_regrouping_keeps_the_answer_of_an_equal_event_and_redoes_what_changed(
    make_client, inbox: Inbox
) -> None:
    calls: list[int] = []

    def event_answer() -> httpx.Response:
        calls.append(1)
        return event_reply()

    client = make_client(answering(event_answer))
    database = database_of(client)
    add_event_photos(inbox, database, DAY_ONE, 5, "a")
    add_event_photos(inbox, database, DAY_TWO, 5, "b")
    set_events()
    start(client)
    wait_for_job(client)
    first_day, second_day = stored_events(client)
    assert len(calls) == 2

    # Uma foto nova no segundo dia muda a assinatura dele; o primeiro dia fica como estava.
    add_photo(inbox, database, "b-nova.jpg", DAY_TWO + timedelta(minutes=70))
    start(client)
    wait_for_job(client)

    after_first, after_second = stored_events(client)
    assert len(calls) == 3
    assert after_first.id == first_day.id
    assert after_second.signature != second_day.signature
    assert after_second.photo_count == 6
    with database.session() as session:
        assert session.query(EventMember).count() == 11


def test_only_photos_with_a_reliable_time_of_day_join_an_event(make_client, inbox: Inbox) -> None:
    client = make_client(answering())
    database = database_of(client)
    add_event_photos(inbox, database, DAY_ONE, 4, "a")
    add_photo(
        inbox,
        database,
        "IMG_20241224_194500.jpg",
        DAY_ONE + timedelta(minutes=45),
        date_source="filename",
    )
    add_photo(
        inbox,
        database,
        "IMG-20241224-WA0001.jpg",
        DAY_ONE + timedelta(minutes=50),
        date_source="filename",
    )
    add_photo(inbox, database, "copiada.jpg", DAY_ONE + timedelta(minutes=55), date_source="mtime")
    add_photo(inbox, database, "sem_data.jpg", None, date_source=None)
    set_events()

    start(client)
    wait_for_job(client)

    (event,) = stored_events(client)
    assert event.photo_count == 5
    overview = client.get(EVENTS).json()
    assert (overview["eligible_photos"], overview["photos_in_events"]) == (8, 5)
    assert overview["standalone_photos"] == 3


def test_without_a_branch_the_events_phase_is_skipped(make_client, inbox: Inbox) -> None:
    event_calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if is_event_call(request):
            event_calls.append(request)
        return reply([NATAL])

    client = make_client(handler)
    add_event_photos(inbox, database_of(client), DAY_ONE, 5, "a")

    start(client)
    wait_for_job(client)

    assert (last_job(client).status, last_job(client).phase) == ("done", "Fotos")
    assert event_calls == []
    assert stored_events(client) == []


def test_a_branch_missing_from_the_tree_skips_the_phase(make_client, inbox: Inbox) -> None:
    client = make_client(answering())
    add_event_photos(inbox, database_of(client), DAY_ONE, 5, "a")
    set_events("Nao/Existe")

    start(client)
    wait_for_job(client)

    assert stored_events(client) == []
    assert last_job(client).phase == "Fotos"


def test_a_branch_without_children_offers_only_the_new_type(make_client, inbox: Inbox) -> None:
    schemas: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if not is_event_call(request):
            return reply([NATAL])
        schemas.append(request.content.decode())
        return event_reply("novo", "Viagem")

    client = make_client(handler)
    add_event_photos(inbox, database_of(client), DAY_ONE, 5, "a")
    set_events(NATAL)

    start(client)
    wait_for_job(client)

    assert '"enum":["novo"]' in schemas[0]
    assert "(nenhum tipo existe ainda)" in schemas[0]
    assert stored_events(client)[0].suggested_name == "Viagem"


def test_an_invalid_answer_is_stored_as_a_failure_and_retrying_sends_it_back(
    make_client, inbox: Inbox
) -> None:
    answers = [event_reply("Aniversário"), event_reply()]
    client = make_client(answering(lambda: answers.pop(0)))
    add_event_photos(inbox, database_of(client), DAY_ONE, 5, "a")
    set_events()
    start(client)
    wait_for_job(client)

    (failed,) = stored_events(client)
    assert failed.status == "failure"
    assert failed.raw_text == '{"tipo": "Aniversário", "nome": ""}'
    assert failed.failure_reason
    assert start(client).json()["status"] == "done"

    start(client, retry_failures=True)
    wait_for_job(client)

    (answered,) = stored_events(client)
    assert (answered.status, answered.event_type) == ("suggestion", "Natal")


def test_an_event_without_any_thumbnail_is_a_failure_and_the_model_is_not_asked(
    make_client, inbox: Inbox
) -> None:
    event_calls: list[int] = []
    client = make_client(answering(lambda: event_calls.append(1) or event_reply()))
    database = database_of(client)
    for index in range(5):
        add_photo(
            inbox, database, f"a{index}.jpg", DAY_ONE + timedelta(minutes=index), thumbnail=False
        )
    set_events()

    start(client)
    wait_for_job(client)

    (event,) = stored_events(client)
    assert event.status == "failure"
    assert event.failure_reason == "Nenhuma miniatura do evento está disponível."
    assert event_calls == []


def test_the_media_limit_counts_the_events_asked_in_the_round(make_client, inbox: Inbox) -> None:
    client = make_client(answering())
    database = database_of(client)
    add_event_photos(inbox, database, DAY_ONE, 5, "a")
    add_event_photos(inbox, database, DAY_TWO, 5, "b")
    set_events()

    start(client, max_items=11)
    wait_for_job(client)

    job = last_job(client)
    assert (job.status, job.stop_reason) == ("stopped", "Chegou no limite de 11 mídias.")
    assert [event.answered_at is not None for event in stored_events(client)] == [True, False]


def test_a_connection_error_in_the_events_phase_stops_without_storing_the_answer(
    make_client, inbox: Inbox
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if is_event_call(request):
            raise httpx.ConnectError("recusou")
        return reply([NATAL])

    client = make_client(handler)
    add_event_photos(inbox, database_of(client), DAY_ONE, 5, "a")
    set_events()

    start(client)
    wait_for_job(client)

    job = last_job(client)
    assert job.status == "stopped"
    assert job.stop_reason is not None
    assert "O evento em curso continua na fila." in job.stop_reason
    (event,) = stored_events(client)
    assert event.answered_at is None


def test_three_http_errors_in_a_row_across_events_stop_the_batch(make_client, inbox: Inbox) -> None:
    client = make_client(answering(lambda: httpx.Response(500)))
    database = database_of(client)
    for day in range(4):
        add_event_photos(inbox, database, DAY_ONE + timedelta(days=day), 5, f"d{day}-")
    set_events()

    start(client)
    wait_for_job(client)

    job = last_job(client)
    assert job.status == "stopped"
    assert job.stop_reason is not None
    assert "3 eventos seguidos falharam" in job.stop_reason


# --- as rotas ---------------------------------------------------------------------------------


def test_the_overview_counts_each_answer_and_lists_the_events(make_client, inbox: Inbox) -> None:
    answers = [event_reply(), event_reply("novo", "Churrasco"), event_reply("Aniversário")]
    client = make_client(answering(lambda: answers.pop(0)))
    database = database_of(client)
    for day in range(3):
        add_event_photos(inbox, database, DAY_ONE + timedelta(days=day), 5, f"d{day}-")
    add_photo(inbox, database, "avulsa.jpg", DAY_ONE + timedelta(days=9))
    set_events()
    start(client)
    wait_for_job(client)

    overview = client.get(EVENTS).json()

    assert {key: overview[key] for key in overview if key != "items"} == {
        "events": 3,
        "waiting": 0,
        "listed_type": 1,
        "new_type": 1,
        "failed": 1,
        "eligible_photos": 16,
        "photos_in_events": 15,
        "standalone_photos": 1,
    }
    assert [item["event_type"] for item in overview["items"]] == ["Natal", None, None]
    assert overview["items"][1]["suggested_name"] == "Churrasco"
    assert overview["items"][0]["photo_count"] == 5


def test_the_mosaic_route_serves_a_jpeg_and_404s_without_thumbnails(
    make_client, inbox: Inbox
) -> None:
    client = make_client(answering())
    database = database_of(client)
    add_event_photos(inbox, database, DAY_ONE, 5, "a")
    set_events()
    start(client)
    wait_for_job(client)
    (event,) = stored_events(client)

    response = client.get(f"/api/events/{event.id}/mosaic")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    # max_side 64: cada célula leva um terço.
    assert Image.open(BytesIO(response.content)).size == (63, 42)
    assert client.get("/api/events/9999/mosaic").status_code == 404
    for item_id in range(1, 6):
        thumbnail_path(item_id).unlink()
    assert client.get(f"/api/events/{event.id}/mosaic").status_code == 404


def test_the_tags_route_lists_the_tree_marking_the_ones_with_children(
    make_client, inbox: Inbox
) -> None:
    client = make_client()

    response = client.get("/api/library/tags")

    assert response.json() == [
        {"path": "Evento", "has_children": True},
        {"path": "Evento/Natal", "has_children": False},
    ]


def test_the_tags_route_without_the_digikam_database_says_to_configure_it(
    make_client, inbox: Inbox
) -> None:
    inbox.save_config(digikam=False)
    client = make_client()

    response = client.get("/api/library/tags")

    assert response.status_code == 400
    assert "Configuração" in response.json()["detail"]


def test_the_events_route_is_empty_before_any_run(make_client, inbox: Inbox) -> None:
    client = make_client()

    overview = client.get(EVENTS).json()

    assert overview["events"] == 0
    assert overview["items"] == []


def test_a_started_job_reports_the_photo_phase_first(make_client, inbox: Inbox) -> None:
    client = make_client(answering())
    add_event_photos(inbox, database_of(client), DAY_ONE, 2, "a")

    response = client.post(RUN, json={}, headers=ORIGIN)

    assert response.json()["phase"] == "Fotos"
    wait_for_job(client)
    with database_of(client).session() as session:
        assert session.query(Job).count() == 1
    assert client.get(FAILURES).json() == []
