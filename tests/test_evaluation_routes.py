import json
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, cast
from urllib.parse import quote

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.classification.group_call import NO_THUMBNAIL_REASON
from backend.config import (
    AppConfig,
    ClassificationConfig,
    DigikamConfig,
    ModelConfig,
    PathsConfig,
    save_config,
)
from backend.digikam.db import read_library
from backend.evaluation.models import EvalGroup, EvalItem, EvalRun
from backend.evaluation.sampling import (
    draw_groups,
    index_tag_moments,
    library_groups,
    unseen_event_tag,
)
from backend.evaluation.service import create_run, make_work
from backend.jobs import Job
from backend.llm import NONE_OF_THESE
from backend.similarity.embedder import EMBEDDING_MODEL as IMAGE_EMBEDDING_MODEL
from backend.similarity.models import PhotoVector
from backend.state import StateDatabase, utc_now
from helpers import (
    ORIGIN,
    FakeEmbedder,
    FakeEmbedderLoader,
    add_album,
    add_image,
    add_root,
    add_tag,
    create_digikam_db,
    digikam_connection,
    fake_model_server,
    image_bytes,
    lm_studio_model,
    start_job,
)
from test_classification_batch import reply

RUNS = "/api/evaluation/runs"
NATAL_PATH, COMIDA_PATH = "Evento/Natal", "Conteúdo/Comida"
NATAL, COMIDA, ANA, INTERNAL, ANIVERSARIO = 2, 4, 6, 8, 9
FIRST_DAY = datetime(2020, 1, 1, 10, 0)
# Longe de todas as datas dos testes: a mídia-âncora mostra que a tag existe em outro momento do
# acervo.
ANCHOR_DAY = datetime(2010, 6, 15, 10, 0)


class Collection:
    """Um acervo sintético: o banco do digiKam e as fotos de verdade numa pasta temporária."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.library = root / "Biblioteca"
        self.library.mkdir()
        self.database = create_digikam_db(root / "digikam4.db")
        self.inbox = root / "Entrada"
        self.inbox.mkdir()
        self._next_id = 1
        self._next_anchor_id = 10_000
        with digikam_connection(self.database) as connection:
            add_tag(connection, 1, 0, "Evento")
            add_tag(connection, NATAL, 1, "Natal")
            add_tag(connection, 3, 0, "Conteúdo")
            add_tag(connection, COMIDA, 3, "Comida")
            add_tag(connection, 5, 0, "Pessoas")
            add_tag(connection, ANA, 5, "Ana", "person")
            add_tag(connection, 7, 0, "_Interno_", "internalTag")
            add_tag(connection, INTERNAL, 7, "Cor")
            add_tag(connection, ANIVERSARIO, 1, "Aniversário")
            add_root(
                connection, 1, f"volumeid:?path={quote(self.library.as_posix(), safe='/:')}", ""
            )
            add_album(connection, 1, 1, "/")

    def add(
        self,
        name: str,
        *tag_ids: int,
        at: datetime | None = None,
        file: bool = True,
        category: int = 1,
    ) -> int:
        """Sem `at`, cada mídia fica um dia depois da anterior e forma um grupo sozinha."""
        image_id = self._next_id
        self._next_id += 1
        moment = at or FIRST_DAY + timedelta(days=image_id)
        with digikam_connection(self.database) as connection:
            add_image(
                connection,
                image_id,
                1,
                name,
                *tag_ids,
                category=category,
                taken=moment.strftime("%Y-%m-%dT%H:%M:%S.000"),
            )
        if file:
            (self.library / name).write_bytes(image_bytes((80, 60)))
        return image_id

    def anchor(self, *tag_ids: int) -> None:
        """Uma mídia sem arquivo, longe no tempo, com as tags: a tag deixa de ser inédita, e a
        mídia nunca entra no sorteio."""
        anchor_id = self._next_anchor_id
        self._next_anchor_id += 1
        with digikam_connection(self.database) as connection:
            add_image(
                connection,
                anchor_id,
                1,
                f"ancora{anchor_id}.jpg",
                *tag_ids,
                taken=ANCHOR_DAY.strftime("%Y-%m-%dT%H:%M:%S.000"),
            )

    def save_config(self, *, model: str = "um-modelo", events_branch: str | None = None) -> None:
        save_config(
            AppConfig(
                digikam=DigikamConfig(database=str(self.database)),
                paths=PathsConfig(inbox=str(self.inbox), library=str(self.library)),
                model=ModelConfig(
                    base_url="http://modelo.test/v1",
                    name=model,
                    max_side=64,
                    timeout_seconds=7,
                ),
                classification=ClassificationConfig(events_branch=events_branch),
            )
        )


@pytest.fixture
def collection(app_dirs: Path) -> Collection:
    collection = Collection(app_dirs)
    collection.anchor(NATAL, COMIDA)
    collection.save_config()
    return collection


def start(client: TestClient, size: int = 200, **options: object) -> httpx.Response:
    return client.post(RUNS, json={"sample_size": size, **options}, headers=ORIGIN)


def wait_for_job(client: TestClient) -> None:
    client.app.state.jobs.wait(10)  # type: ignore[attr-defined]


def database_of(client: TestClient) -> StateDatabase:
    return client.app.state.database  # type: ignore[attr-defined]


def groups_of(client: TestClient, run_id: int) -> list[EvalGroup]:
    with database_of(client).session() as session:
        return list(
            session.query(EvalGroup).where(EvalGroup.run_id == run_id).order_by(EvalGroup.id)
        )


def items_of(client: TestClient, run_id: int) -> list[EvalItem]:
    with database_of(client).session() as session:
        return list(
            session.query(EvalItem)
            .join(EvalGroup, EvalGroup.id == EvalItem.group_id)
            .where(EvalGroup.run_id == run_id)
            .order_by(EvalItem.id)
        )


def schema_of(request: httpx.Request) -> dict[str, Any]:
    return json.loads(request.content)["response_format"]["json_schema"]["schema"]


def text_of(request: httpx.Request) -> str:
    return json.loads(request.content)["messages"][0]["content"][0]["text"]


# --- o acervo vira grupos pelo tempo --------------------------------------------------------


def test_the_library_groups_are_the_visible_photos_on_disk_with_a_suggestible_tag_cut_by_the_gap(
    collection: Collection,
) -> None:
    day = datetime(2024, 3, 1, 10, 0)
    first = collection.add("a1.jpg", NATAL, at=day)
    second = collection.add("a2.jpg", NATAL, COMIDA, at=day + timedelta(hours=3))
    third = collection.add("a3.jpg", COMIDA, at=day + timedelta(hours=6, minutes=1))
    far = collection.add("b1.jpg", COMIDA, at=day + timedelta(days=2))
    # Fora: só tag de pessoa, só tag interna, sem tag, sem arquivo e vídeo.
    collection.add("ana.jpg", ANA, at=day)
    collection.add("interna.jpg", INTERNAL, at=day)
    collection.add("sem_tag.jpg", at=day)
    collection.add("sumiu.jpg", NATAL, at=day, file=False)
    collection.add("video.mp4", NATAL, at=day, category=2)
    library = read_library(collection.database, drives=dict)

    groups = library_groups(library, [tag.path for tag in library.suggestible_tags])

    # 3 horas exatas seguem no grupo; 3 horas e 1 minuto abrem outro.
    assert [[item.id for item in group] for group in groups] == [[first, second], [third], [far]]


def test_the_same_seed_over_the_same_groups_draws_the_same_sample(collection: Collection) -> None:
    for number in range(10):
        collection.add(f"foto{number}.jpg", NATAL)
    library = read_library(collection.database, drives=dict)
    groups = library_groups(library, [NATAL_PATH])

    sample = draw_groups(groups, 4, seed=11)

    assert len(sample) == 4
    assert draw_groups(groups, 4, seed=11) == sample
    assert draw_groups(list(reversed(groups)), 4, seed=11) == sample
    assert len(draw_groups(groups, 99, seed=11)) == 10


# --- o evento inédito pela regra -------------------------------------------------------------


def unseen_tag_of(collection: Collection, first: int) -> str | None:
    """A tag inédita do grupo que começa na mídia `first`, pela regra de dois dias."""
    library = read_library(collection.database, drives=dict)
    suggestible = {tag.path for tag in library.suggestible_tags}
    (group,) = (g for g in library_groups(library, suggestible) if g[0].id == first)
    return unseen_event_tag(group, index_tag_moments(library.items, suggestible), suggestible)


def test_a_tag_seen_only_within_two_days_of_the_group_is_unseen_and_beyond_that_it_is_not(
    collection: Collection,
) -> None:
    day = datetime(2024, 5, 10, 19, 0)
    group = collection.add("a.jpg", ANIVERSARIO, at=day)
    # Exatamente 2 dias depois do fim do grupo ainda é o mesmo evento.
    collection.add("b.jpg", ANIVERSARIO, at=day + timedelta(days=2))
    assert unseen_tag_of(collection, group) == ANIVERSARIO_PATH

    # Um minuto além: o acervo viu a tag em outro momento.
    collection.add("c.jpg", ANIVERSARIO, at=day + timedelta(days=2, minutes=1))
    assert unseen_tag_of(collection, group) is None


def test_a_media_of_the_tag_without_a_date_elsewhere_in_the_library_makes_it_not_unseen(
    collection: Collection,
) -> None:
    group = collection.add("a.jpg", ANIVERSARIO, at=datetime(2024, 5, 10, 19, 0))
    assert unseen_tag_of(collection, group) == ANIVERSARIO_PATH

    with digikam_connection(collection.database) as connection:
        add_image(connection, 500, 1, "sem_data.jpg", ANIVERSARIO)

    assert unseen_tag_of(collection, group) is None


def test_the_most_common_tag_of_the_group_is_the_one_judged_and_the_deeper_wins_a_tie(
    collection: Collection,
) -> None:
    day = datetime(2024, 5, 10, 19, 0)
    with digikam_connection(collection.database) as connection:
        add_tag(connection, 20, ANIVERSARIO, "Maria")
    first = collection.add("a.jpg", COMIDA, at=day)
    collection.add("b.jpg", ANIVERSARIO, 20, at=day + timedelta(minutes=10))
    collection.add("c.jpg", ANIVERSARIO, 20, at=day + timedelta(minutes=20))
    # Comida aparece em outro dia do acervo; Aniversário e Maria somam 2 cada no grupo.
    collection.add("d.jpg", COMIDA, at=day + timedelta(days=30))

    assert unseen_tag_of(collection, first) == f"{ANIVERSARIO_PATH}/Maria"


def test_a_library_with_one_suggestible_tag_has_no_unseen_event(app_dirs: Path) -> None:
    only = Collection(app_dirs)
    with digikam_connection(only.database) as connection:
        connection.execute("DELETE FROM Tags WHERE id NOT IN (1, ?)", (NATAL,))
    first = only.add("a.jpg", NATAL, at=datetime(2024, 5, 10, 19, 0))

    assert unseen_tag_of(only, first) is None


# --- o calendário de cada grupo -------------------------------------------------------------


def test_the_calendar_of_a_group_leaves_out_its_own_year(collection: Collection) -> None:
    collection.add("aniv.jpg", ANIVERSARIO, at=datetime(2021, 12, 20, 10, 0))
    collection.add("natal22.jpg", NATAL, at=datetime(2022, 12, 24, 10, 0))
    collection.add("natal23.jpg", NATAL, at=datetime(2023, 12, 25, 10, 0))
    collection.add("natal24.jpg", NATAL, at=datetime(2024, 12, 24, 10, 0))
    # Janeiro fica a mais de 7 dias de 24 de dezembro.
    collection.add("janeiro.jpg", NATAL, at=datetime(2023, 1, 5, 10, 0))
    config = AppConfig(classification=ClassificationConfig(events_branch="Evento"))
    library = read_library(collection.database, drives=dict)
    database = StateDatabase()
    database.open()
    with database.session() as session:
        run = create_run(session, config, library, 10, model="m", seed=1)
        run_id = run.id
        starts = {
            group.starts_at.year: group.calendar
            for group in session.query(EvalGroup).where(EvalGroup.run_id == run_id)
            if group.starts_at is not None and group.starts_at.month == 12
        }
    database.close()

    assert starts[2024] == [
        {"tag": NATAL_PATH, "media": 2, "years": [2022, 2023]},
        {"tag": "Evento/Aniversário", "media": 1, "years": [2021]},
    ]
    assert starts[2022] == [
        {"tag": NATAL_PATH, "media": 2, "years": [2023, 2024]},
        {"tag": "Evento/Aniversário", "media": 1, "years": [2021]},
    ]


def test_the_request_carries_the_calendar_only_when_the_run_uses_it(
    make_client, collection: Collection
) -> None:
    collection.save_config(events_branch="Evento")
    collection.add("antiga.jpg", NATAL, at=datetime(2023, 12, 25, 10, 0))
    collection.add("atual.jpg", NATAL, at=datetime(2024, 12, 24, 10, 0))
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return reply(NATAL_PATH)

    client = make_client(handler)

    start(client, use_calendar=True)
    wait_for_job(client)
    with_calendar = [text_of(request) for request in seen]
    seen.clear()
    start(client, use_calendar=False)
    wait_for_job(client)
    without_calendar = [text_of(request) for request in seen]

    assert len(with_calendar) == len(without_calendar) == 2
    assert all("perto desta data em" in text for text in with_calendar)
    assert any("- Evento/Natal: perto desta data em 2023" in text for text in with_calendar)
    assert not any("perto desta data em" in text for text in without_calendar)
    runs = {run["use_calendar"] for run in client.get(RUNS).json()}
    assert runs == {True, False}


# --- criar e rodar a rodada -----------------------------------------------------------------


def test_the_run_stores_what_explains_it_and_each_group_gets_the_result(
    make_client, collection: Collection
) -> None:
    collection.save_config(events_branch="Evento")
    for number in range(3):
        collection.add(f"natal{number}.jpg", NATAL)
    collection.add("ana.jpg", ANA)
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return reply(NATAL_PATH, "Uma ceia.")

    client = make_client(handler)
    response = start(client, size=50, mosaic_size=4, use_calendar=False)
    wait_for_job(client)

    assert response.status_code == 200
    info = client.get(RUNS).json()[0]
    assert (info["status"], info["processed"], info["total"]) == ("done", 3, 3)
    assert (info["model"], info["max_side"], info["requested_size"]) == ("um-modelo", 64, 50)
    assert (info["mosaic_size"], info["use_calendar"], info["events_branch"]) == (
        4,
        False,
        "Evento",
    )
    assert len(seen) == 3
    groups = groups_of(client, info["id"])
    assert all(group.status == "done" and group.group_tag == NATAL_PATH for group in groups)
    assert all(group.seconds is not None and group.calls == 1 for group in groups)
    assert {group.description for group in groups} == {"Uma ceia."}
    # As tags verdadeiras ficam no banco e não vão ao modelo.
    assert "Ana" not in text_of(seen[0])
    assert {tuple(item.true_tags) for item in items_of(client, info["id"])} == {(NATAL_PATH,)}


def test_the_job_counts_media_and_each_mosaic_holds_at_most_the_chosen_size(
    make_client, collection: Collection
) -> None:
    day = datetime(2024, 3, 1, 10, 0)
    for number in range(10):
        collection.add(f"f{number}.jpg", NATAL, at=day + timedelta(minutes=10 * number))
    seen: list[httpx.Request] = []
    totals: list[int] = []
    holder: dict[str, TestClient] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        current = holder["client"].get("/api/jobs/current").json()
        if current is not None:
            totals.append(current["total"])
        return reply(NATAL_PATH)

    client = make_client(handler)
    holder["client"] = client

    start(client, mosaic_size=9)
    wait_for_job(client)
    nine = len(seen)
    seen.clear()
    start(client, mosaic_size=4)
    wait_for_job(client)

    # 10 mídias: 5 + 5 num mosaico de até 9, 4 + 3 + 3 num de até 4.
    assert nine == 2
    assert len(seen) == 3
    assert set(totals) == {10}
    cells = [
        len(schema_of(request)["properties"]["outliers"]["items"]["properties"]["number"]["enum"])
        for request in seen
    ]
    assert cells == [4, 3, 3]
    nine_run, four_run = sorted(client.get(RUNS).json(), key=lambda run: run["id"])
    assert (nine_run["mosaic_size"], four_run["mosaic_size"]) == (9, 4)
    assert [group.calls for group in groups_of(client, four_run["id"])] == [3]


def test_the_run_stores_the_resolved_model_name_not_the_empty_string(
    make_client, collection: Collection
) -> None:
    collection.save_config(model="")
    collection.add("natal.jpg", NATAL)
    requests: list[httpx.Request] = []
    handler = fake_model_server(
        lm_studio=[lm_studio_model("carregado", "loaded")],
        chat=lambda request: reply(NATAL_PATH),
        requests=requests,
    )
    client = make_client(handler)

    start(client, size=50)
    wait_for_job(client)

    assert client.get(RUNS).json()[0]["model"] == "carregado"
    chats = [json.loads(r.content) for r in requests if r.method == "POST"]
    assert {body["model"] for body in chats} == {"carregado"}


def test_the_run_does_not_start_when_no_model_is_loaded(
    make_client, collection: Collection
) -> None:
    collection.save_config(model="")
    collection.add("natal.jpg", NATAL)
    client = make_client(fake_model_server(lm_studio=[lm_studio_model("a", "not-loaded")]))

    response = start(client)

    assert response.status_code == 400
    assert "Carregue um modelo de visão no servidor" in response.json()["detail"]
    assert client.get(RUNS).json() == []


def test_the_run_freezes_the_tag_list_and_resume_uses_the_stored_model_and_list(
    make_client, collection: Collection
) -> None:
    for number in range(3):
        collection.add(f"natal{number}.jpg", NATAL)
    seen: list[httpx.Request] = []
    holder: dict[str, TestClient] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if len(seen) == 1:
            holder["client"].app.state.jobs.request_stop()  # type: ignore[attr-defined]
        return reply(NATAL_PATH)

    client = make_client(handler)
    holder["client"] = client
    start(client, size=50)
    wait_for_job(client)
    run_id = client.get(RUNS).json()[0]["id"]

    # A árvore e a configuração mudam depois da parada.
    with digikam_connection(collection.database) as connection:
        add_tag(connection, 10, 1, "Páscoa")
    collection.save_config(model="outro-modelo")
    response = client.post(f"{RUNS}/{run_id}/resume", headers=ORIGIN)
    wait_for_job(client)

    assert response.status_code == 200
    assert len(seen) == 3
    bodies = [json.loads(request.content) for request in seen]
    assert {body["model"] for body in bodies} == {"um-modelo"}
    for request in seen:
        properties = schema_of(request)["properties"]
        assert "Evento/Páscoa" not in properties["tag"]["enum"]
        assert "Evento/Páscoa" not in properties["alternatives"]["items"]["enum"]


def test_stopping_ends_after_the_group_in_progress_and_resuming_does_only_what_is_missing(
    make_client, collection: Collection
) -> None:
    for number in range(4):
        collection.add(f"natal{number}.jpg", NATAL)
    calls: list[str] = []
    holder: dict[str, TestClient] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append("call")
        if len(calls) == 1:
            holder["client"].post("/api/jobs/stop", headers=ORIGIN)
        return reply(NATAL_PATH)

    client = make_client(handler)
    holder["client"] = client
    start(client, size=50)
    wait_for_job(client)

    stopped = client.get(RUNS).json()[0]
    assert (stopped["status"], stopped["processed"], stopped["total"]) == ("stopped", 1, 4)
    assert len(calls) == 1

    client.post(f"{RUNS}/{stopped['id']}/resume", headers=ORIGIN)
    wait_for_job(client)

    finished = client.get(RUNS).json()[0]
    assert (finished["status"], finished["processed"]) == ("done", 4)
    # O primeiro grupo não volta ao modelo: 1 da primeira passada e 3 da retomada.
    assert len(calls) == 4


def test_each_result_is_in_the_database_before_the_next_group_starts(
    make_client, collection: Collection
) -> None:
    for number in range(3):
        collection.add(f"natal{number}.jpg", NATAL)
    done_when_each_call_started: list[int] = []
    holder: dict[str, TestClient] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        client = holder["client"]
        runs = client.get(RUNS).json()
        if runs:
            done = sum(group.status == "done" for group in groups_of(client, runs[0]["id"]))
            done_when_each_call_started.append(done)
        return reply(NATAL_PATH)

    client = make_client(handler)
    holder["client"] = client
    start(client, size=50)
    wait_for_job(client)

    assert done_when_each_call_started == [0, 1, 2]


def test_a_second_run_and_a_resume_wait_in_the_queue_while_one_runs(
    make_client, collection: Collection
) -> None:
    collection.add("natal.jpg", NATAL)
    entered, release = threading.Event(), threading.Event()

    def handler(request: httpx.Request) -> httpx.Response:
        entered.set()
        release.wait(10)
        return reply(NATAL_PATH)

    client = make_client(handler)
    first = start(client)
    assert entered.wait(10)

    second = start(client)
    resumed = client.post(f"{RUNS}/{first.json()['id']}/resume", headers=ORIGIN)
    current = client.get("/api/jobs/current").json()
    overview = client.get("/api/jobs").json()

    assert second.status_code == 200
    assert resumed.status_code == 200
    assert (current["status"], current["kind"], current["total"]) == ("running", "evaluation", 1)
    assert [job["status"] for job in overview["queued"]] == ["queued", "queued"]
    assert [job["subject_id"] for job in overview["queued"]][1] == first.json()["id"]
    # A rodada que espera na fila aparece como `queued`; a que roda segue `running`.
    runs = {run["id"]: run["status"] for run in client.get(RUNS).json()}
    assert runs == {first.json()["id"]: "running", second.json()["id"]: "queued"}
    assert second.json()["status"] == "queued"
    release.set()
    wait_for_job(client)
    assert client.get("/api/jobs/current").json() is None
    assert len(client.get(RUNS).json()) == 2
    # Retomar uma rodada que o trabalho em curso já terminou não tem o que fazer.
    finished = client.get("/api/jobs").json()["recent"]
    assert finished[0]["stop_reason"] == "A rodada já processou todos os grupos."


def test_a_file_that_vanishes_after_the_draw_becomes_a_gray_cell_and_the_group_is_answered(
    make_client, collection: Collection
) -> None:
    day = datetime(2024, 3, 1, 10, 0)
    collection.add("fica.jpg", NATAL, at=day)
    collection.add("vai_sumir.jpg", NATAL, at=day + timedelta(minutes=5))
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return reply(NATAL_PATH)

    client = make_client(handler)
    database = database_of(client)
    library = read_library(collection.database, drives=dict)
    # A rodada nasce sem iniciar o trabalho: o arquivo some entre o sorteio e a chamada.
    with database.session() as session:
        run_id = create_run(session, AppConfig(), library, 10, model="m").id
    (collection.library / "vai_sumir.jpg").unlink()
    start_job(
        client.app.state.jobs,  # type: ignore[attr-defined]
        "evaluation",
        run_id,
        done=0,
        total=2,
        work=make_work(database, run_id, timeout=5, transport=httpx.MockTransport(handler)),
    )
    wait_for_job(client)

    (group,) = groups_of(client, run_id)
    assert (group.status, group.calls) == ("done", 1)
    assert len(calls) == 1


def test_a_group_with_no_image_that_opens_fails_without_calling_the_model(
    make_client, collection: Collection
) -> None:
    collection.add("quebrada.jpg", NATAL)
    (collection.library / "quebrada.jpg").write_bytes(b"isto nao e uma imagem")
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return reply(NATAL_PATH)

    client = make_client(handler)
    start(client)
    wait_for_job(client)

    (group,) = groups_of(client, client.get(RUNS).json()[0]["id"])
    assert group.status == "failed"
    assert group.failure_reason == NO_THUMBNAIL_REASON
    assert (group.raw_text, group.calls) == (None, 0)
    assert calls == []


def test_a_model_failure_is_recorded_with_the_reason_and_the_raw_text(
    make_client, collection: Collection
) -> None:
    collection.add("natal.jpg", NATAL)
    client = make_client(lambda request: httpx.Response(500, text="quebrou"))

    start(client)
    wait_for_job(client)

    (group,) = groups_of(client, client.get(RUNS).json()[0]["id"])
    assert (group.status, group.failure_reason, group.raw_text) == (
        "failed",
        "erro HTTP 500",
        "quebrou",
    )


# --- o acerto e o teto, num caso feito à mão ------------------------------------------------


def run_with_answers(
    make_client, collection: Collection, answers: dict[str, httpx.Response]
) -> tuple[TestClient, int]:
    """Roda uma rodada que sorteia todos os grupos; `answers` diz a resposta de cada grupo pelo
    nome da primeira mídia dele, porque a ordem do sorteio é só do sorteio."""
    order: list[str] = []
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append("call")
        return answers[order[len(calls) - 1]]

    client = make_client(handler)
    database = database_of(client)
    library = read_library(collection.database, drives=dict)
    with database.session() as session:
        run_id = create_run(session, AppConfig(), library, 100, model="m", seed=3).id
    for group in groups_of(client, run_id):
        first = min(
            (item for item in items_of(client, run_id) if item.group_id == group.id),
            key=lambda item: item.id,
        )
        order.append(Path(first.path).name)
    start_job(
        client.app.state.jobs,  # type: ignore[attr-defined]
        "evaluation",
        run_id,
        done=0,
        total=len(items_of(client, run_id)),
        work=make_work(database, run_id, timeout=5, transport=httpx.MockTransport(handler)),
    )
    wait_for_job(client)
    return client, run_id


def test_accuracy_and_ceiling_come_out_right_in_a_case_worked_by_hand(
    make_client, collection: Collection
) -> None:
    def at(day: int, hour: int = 10, minute: int = 0) -> datetime:
        return datetime(2024, 3, day, hour, minute)

    # G1: 3 mídias com Natal; o modelo dá Natal. 3 acertos, teto 3.
    collection.add("a1.jpg", NATAL, at=at(1))
    collection.add("a2.jpg", NATAL, at=at(1, 10, 30))
    collection.add("a3.jpg", NATAL, COMIDA, at=at(1, 11))
    # G2: 2 mídias com Comida e 1 com Natal; o modelo dá Comida. 2 acertos, teto 2.
    collection.add("b1.jpg", COMIDA, at=at(2))
    collection.add("b2.jpg", COMIDA, at=at(2, 10, 30))
    collection.add("b3.jpg", NATAL, at=at(2, 11))
    # G3: 2 mídias com Natal; o modelo dá Comida. 0 acertos, teto 2.
    collection.add("c1.jpg", NATAL, at=at(3))
    collection.add("c2.jpg", NATAL, at=at(3, 10, 30))
    # G4: nenhuma destas. 0 acertos, teto 1.
    collection.add("d1.jpg", NATAL, at=at(4))
    # G5: o modelo dá Natal e marca a segunda mídia como Comida. 2 acertos, teto 1.
    collection.add("e1.jpg", NATAL, at=at(5))
    collection.add("e2.jpg", COMIDA, at=at(5, 10, 30))
    # G6: o servidor quebra; fica fora do acerto e do teto.
    collection.add("f1.jpg", NATAL, at=at(6))
    # Fora da amostra: só tag de pessoa.
    collection.add("ana.jpg", ANA, at=at(7))
    client, run_id = run_with_answers(
        make_client,
        collection,
        {
            "a1.jpg": reply(NATAL_PATH),
            "b1.jpg": reply(COMIDA_PATH),
            "c1.jpg": reply(COMIDA_PATH),
            "d1.jpg": reply(NONE_OF_THESE),
            "e1.jpg": reply(NATAL_PATH, outliers=[(2, COMIDA_PATH)]),
            "f1.jpg": httpx.Response(500, text="quebrou"),
        },
    )

    body = client.get(f"{RUNS}/{run_id}").json()

    report = body["report"]
    assert report["levels"]["exact"] == {"hits": 7, "total": 11}
    assert report["ceiling"] == {"hits": 9, "total": 11}
    assert report["groups"] == {"total": 5, "tag": 4, "new_tag": 0, "none_of_these": 1}
    assert report["calls"] == 6
    assert report["failures"]["processed"] == 6
    assert report["failures"]["failed"] == 1
    assert report["failures"]["reasons"] == [{"reason": "erro HTTP 500", "count": 1}]
    assert report["pending"] == 0
    by_tag = {stat["tag"]: stat for stat in report["tags"]}
    assert by_tag[NATAL_PATH] == {"tag": NATAL_PATH, "with_tag": 8, "given": 4, "hits": 4}
    assert by_tag[COMIDA_PATH] == {"tag": COMIDA_PATH, "with_tag": 4, "given": 6, "hits": 3}
    run = body["run"]
    assert (run["processed"], run["total"]) == (6, 6)
    assert (run["hits"], run["counted"], run["ceiling_hits"]) == (7, 11, 9)


# --- relatório e rotas ----------------------------------------------------------------------


def test_the_report_route_has_the_projection_from_the_inbox_now(
    make_client, collection: Collection
) -> None:
    collection.add("natal.jpg", NATAL)
    collection.add("comida.jpg", COMIDA)
    (collection.inbox / "viagem").mkdir()
    for name in ("a.jpg", "viagem/b.HEIC", "viagem/c.png"):
        (collection.inbox / name).write_bytes(b"x")
    (collection.inbox / "video.mp4").write_bytes(b"x")
    client = make_client(lambda request: reply(NATAL_PATH))
    start(client)
    wait_for_job(client)
    run_id = client.get(RUNS).json()[0]["id"]

    body = client.get(f"{RUNS}/{run_id}").json()

    assert body["run"]["id"] == run_id
    assert body["report"]["groups"]["total"] == 2
    assert body["report"]["levels"]["exact"] == {"hits": 1, "total": 2}
    assert body["report"]["timing"]["inbox_photos"] == 3
    assert body["report"]["timing"]["projected_hours"] > 0
    assert (body["run"]["hits"], body["run"]["counted"]) == (1, 2)


def test_a_stopped_run_has_the_partial_report(make_client, collection: Collection) -> None:
    for number in range(3):
        collection.add(f"natal{number}.jpg", NATAL)
    holder: dict[str, TestClient] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        holder["client"].app.state.jobs.request_stop()  # type: ignore[attr-defined]
        return reply(NATAL_PATH)

    client = make_client(handler)
    holder["client"] = client
    start(client)
    wait_for_job(client)

    report = client.get(f"{RUNS}/{client.get(RUNS).json()[0]['id']}").json()["report"]
    assert (report["groups"]["total"], report["pending"]) == (1, 2)
    assert report["levels"]["exact"] == {"hits": 1, "total": 1}


def test_unknown_run_is_404_and_resuming_a_finished_run_has_nothing_to_do(
    make_client, collection: Collection
) -> None:
    collection.add("natal.jpg", NATAL)
    client = make_client(lambda request: reply(NONE_OF_THESE))

    assert client.get(f"{RUNS}/99").status_code == 404
    assert client.post(f"{RUNS}/99/resume", headers=ORIGIN).status_code == 404

    start(client)
    wait_for_job(client)
    run_id = client.get(RUNS).json()[0]["id"]
    resumed = client.post(f"{RUNS}/{run_id}/resume", headers=ORIGIN)
    assert resumed.status_code == 200
    last = client.get("/api/jobs").json()["recent"][0]
    assert (last["status"], last["stop_reason"]) == (
        "done",
        "A rodada já processou todos os grupos.",
    )


def test_without_photos_with_tags_the_run_is_refused(make_client, collection: Collection) -> None:
    collection.add("sem_tag.jpg")
    client = make_client(lambda request: reply(NONE_OF_THESE))

    response = start(client)

    assert response.status_code == 400
    assert client.get(RUNS).json() == []


def test_without_a_model_the_run_is_refused(make_client, collection: Collection) -> None:
    collection.save_config(model="")
    response = start(make_client())
    assert response.status_code == 400
    assert "modelo" in response.json()["detail"]


def test_routes_that_change_something_ask_for_the_origin(
    make_client, collection: Collection
) -> None:
    client = make_client()

    assert client.post(RUNS, json={"sample_size": 5}).status_code == 403
    assert client.post(f"{RUNS}/1/resume").status_code == 403
    assert client.post("/api/jobs/stop").status_code == 403


def test_the_sample_size_must_be_positive(make_client, collection: Collection) -> None:
    response = make_client().post(RUNS, json={"sample_size": 0}, headers=ORIGIN)
    assert response.status_code == 422


@pytest.mark.parametrize("size", [0, 5, 16])
def test_the_mosaic_holds_4_or_9_media(make_client, collection: Collection, size: int) -> None:
    response = make_client().post(
        RUNS, json={"sample_size": 5, "mosaic_size": size}, headers=ORIGIN
    )
    assert response.status_code == 422


# --- ao abrir o app -------------------------------------------------------------------------


def test_the_running_job_becomes_interrupted_when_the_app_opens_and_can_be_resumed(
    make_client, collection: Collection
) -> None:
    collection.add("natal.jpg", NATAL)
    # O app anterior morreu no meio: o estado ficou com uma rodada e um trabalho `running`.
    database = StateDatabase()
    database.open()
    with database.session() as session:
        run = EvalRun(
            created_at=utc_now(),
            base_url="http://modelo.test/v1",
            model="um-modelo",
            max_side=64,
            tag_paths=[NATAL_PATH],
            branches=["Evento"],
            requested_size=5,
            seed=1,
            mosaic_size=9,
            use_calendar=True,
            events_branch=None,
            similar_photos=False,
        )
        session.add(run)
        session.flush()
        group = EvalGroup(run_id=run.id, calendar=[], status="pending")
        session.add(group)
        session.flush()
        session.add(
            EvalItem(
                group_id=group.id,
                digikam_image_id=1,
                path=str(collection.library / "natal.jpg"),
                true_tags=[NATAL_PATH],
            )
        )
        session.add(
            Job(
                kind="evaluation",
                subject_id=run.id,
                status="running",
                done=0,
                total=1,
                started_at=utc_now(),
            )
        )
        session.commit()
    database.close()

    client = make_client(lambda request: reply(NATAL_PATH))

    assert client.get("/api/jobs/current").json() is None
    (info,) = client.get(RUNS).json()
    assert info["status"] == "interrupted"

    resumed = client.post(f"{RUNS}/{info['id']}/resume", headers=ORIGIN)
    wait_for_job(client)
    assert resumed.status_code == 200
    assert client.get(RUNS).json()[0]["status"] == "done"


# --- o evento inédito simulado --------------------------------------------------------------

EMBEDDING_MODEL = "modelo-de-embedding"
ANIVERSARIO_PATH = "Evento/Aniversário"
UNSEEN_DAY = datetime(2024, 5, 10, 19, 0)


def tag_list_of(request: httpx.Request) -> list[str]:
    return schema_of(request)["properties"]["tag"]["enum"]


def embeddings_of(vectors: dict[str, list[float]]):
    """O `/v1/embeddings` falso: o vetor de cada texto vem de `vectors`."""

    def handler(request: httpx.Request) -> httpx.Response:
        texts = json.loads(request.content)["input"]
        data = [{"index": number, "embedding": vectors[text]} for number, text in enumerate(texts)]
        return httpx.Response(200, json={"data": data})

    return handler


def add_unseen_collection(collection: Collection) -> None:
    """Um evento só do dia 10 de maio de 2024 (o grupo, e a mídia do dia seguinte), e um Natal que
    o acervo já viu em outra época."""
    collection.add("aniv1.jpg", ANIVERSARIO, at=UNSEEN_DAY)
    collection.add("aniv2.jpg", ANIVERSARIO, at=UNSEEN_DAY + timedelta(minutes=30))
    collection.add("natal1.jpg", NATAL, at=datetime(2024, 3, 1, 10, 0))
    collection.add("natal2.jpg", NATAL, at=datetime(2024, 8, 1, 10, 0))


def unseen_chat(request: httpx.Request) -> httpx.Response:
    """O modelo que, sem a tag do aniversário na lista, propõe uma tag nova para ele."""
    if ANIVERSARIO_PATH in text_of(request):
        return reply(NATAL_PATH)
    return reply("novo", new_tag=("Evento", "Festa de Maria"))


def hidden_tags_of(client: TestClient, run_id: int) -> dict[str, str | None]:
    """A tag escondida de cada grupo, pelo nome da primeira mídia dele."""
    items = items_of(client, run_id)
    return {
        Path(
            min((item for item in items if item.group_id == group.id), key=lambda i: i.id).path
        ).name: group.hidden_tag
        for group in groups_of(client, run_id)
    }


def run_report(client: TestClient, run_id: int) -> dict[str, Any]:
    return client.get(f"{RUNS}/{run_id}").json()["report"]


def test_the_most_common_tag_of_an_unseen_event_leaves_the_list_sent_to_the_model(
    make_client, collection: Collection
) -> None:
    add_unseen_collection(collection)
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return reply(NATAL_PATH)

    client = make_client(handler)
    start(client, size=50)
    wait_for_job(client)

    run_id = client.get(RUNS).json()[0]["id"]
    assert hidden_tags_of(client, run_id) == {
        "aniv1.jpg": ANIVERSARIO_PATH,
        "natal1.jpg": None,
        "natal2.jpg": None,
    }
    # Uma chamada por grupo: a do evento inédito não leva a tag do aniversário em lugar nenhum.
    lists = [tag_list_of(request) for request in seen]
    assert sorted(ANIVERSARIO_PATH in tags for tags in lists) == [False, True, True]
    unseen = next(request for request in seen if ANIVERSARIO_PATH not in tag_list_of(request))
    assert ANIVERSARIO_PATH not in text_of(unseen)
    content = schema_of(unseen)["properties"]["outliers"]["items"]["properties"]["tag"]["enum"]
    assert ANIVERSARIO_PATH not in content


def test_an_event_that_exists_far_away_in_the_library_is_not_unseen(
    make_client, collection: Collection
) -> None:
    add_unseen_collection(collection)
    # O aniversário da mesma pessoa, um ano antes: a tag já existe no acervo.
    collection.add("aniv_antigo.jpg", ANIVERSARIO, at=UNSEEN_DAY - timedelta(days=365))
    client = make_client(lambda request: reply(NATAL_PATH))

    start(client, size=50)
    wait_for_job(client)

    run_id = client.get(RUNS).json()[0]["id"]
    assert set(hidden_tags_of(client, run_id).values()) == {None}


def test_a_media_next_to_the_group_in_another_year_does_not_bring_the_hidden_tag_back_by_calendar(
    make_client, collection: Collection
) -> None:
    collection.save_config(events_branch="Evento")
    # O mesmo aniversário, passando da meia-noite do ano novo: dois grupos, um em cada ano.
    collection.add("aniv1.jpg", ANIVERSARIO, at=datetime(2024, 12, 31, 22, 0))
    collection.add("aniv2.jpg", ANIVERSARIO, at=datetime(2025, 1, 1, 11, 0))
    collection.add("natal1.jpg", NATAL, at=datetime(2024, 3, 1, 10, 0))
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return reply(NATAL_PATH)

    client = make_client(handler)
    start(client, size=50)
    wait_for_job(client)

    run_id = client.get(RUNS).json()[0]["id"]
    hidden = hidden_tags_of(client, run_id)
    assert (hidden["aniv1.jpg"], hidden["aniv2.jpg"]) == (ANIVERSARIO_PATH, ANIVERSARIO_PATH)
    assert all(
        ANIVERSARIO_PATH not in text_of(request)
        for request in seen
        if ANIVERSARIO_PATH not in tag_list_of(request)
    )
    stored = {group.hidden_tag: group.calendar for group in groups_of(client, run_id)}
    assert stored[ANIVERSARIO_PATH] == []


def test_a_new_tag_in_the_right_branch_is_a_hit_and_its_name_is_measured_by_embedding(
    make_client, collection: Collection
) -> None:
    add_unseen_collection(collection)
    requests: list[httpx.Request] = []
    handler = fake_model_server(
        lm_studio=[
            lm_studio_model("um-modelo", "loaded"),
            lm_studio_model(EMBEDDING_MODEL, "not-loaded", "embeddings"),
        ],
        chat=unseen_chat,
        embeddings=embeddings_of({"Festa de Maria": [1.0, 0.0], "Aniversário": [1.0, 1.0]}),
        requests=requests,
    )
    client = make_client(handler)

    start(client, size=50)
    wait_for_job(client)

    run_id = client.get(RUNS).json()[0]["id"]
    report = run_report(client, run_id)
    assert report["unseen"] == {
        "groups": 1,
        "media": 2,
        "new_tag": 1,
        "existing_tag": 0,
        "none_of_these": 0,
        "branch": {"hits": 1, "total": 1},
        "type": {"hits": 1, "total": 1},
    }
    quality = report["name_quality"]
    assert (quality["proposed"], quality["measured"]) == (1, 1)
    assert quality["mean_similarity"] == pytest.approx(0.7071, abs=1e-4)
    assert (quality["embedding_model"], quality["reason"]) == (EMBEDDING_MODEL, None)
    # O acerto por nível e o esforço olham só os grupos com a lista inteira (os dois Natais).
    assert report["levels"]["exact"] == {"hits": 2, "total": 2}
    assert report["one_click"] == {"hits": 2, "total": 2}
    embedded = [json.loads(r.content) for r in requests if r.url.path == "/v1/embeddings"]
    assert [body["model"] for body in embedded] == [EMBEDDING_MODEL]
    assert embedded[0]["input"] == ["Festa de Maria", "Aniversário"]
    # A rodada guarda o modelo que mediu; o tempo por mídia não inclui o pedido de embedding.
    with database_of(client).session() as session:
        assert session.get(EvalRun, run_id).embedding_model == EMBEDDING_MODEL  # type: ignore[union-attr]


def test_the_ideal_tag_is_stored_with_the_real_path_and_counted_in_the_report(
    make_client, collection: Collection
) -> None:
    for number in range(2):
        collection.add(f"natal{number}.jpg", NATAL)
    client = make_client(lambda request: reply(NATAL_PATH, ideal_tag="evento / NATAL"))

    start(client, size=50)
    wait_for_job(client)

    run_id = client.get(RUNS).json()[0]["id"]
    assert {group.ideal_tag for group in groups_of(client, run_id)} == {NATAL_PATH}
    ideal = run_report(client, run_id)["ideal"]
    assert ideal["exact"] == {"hits": 2, "total": 2}
    assert ideal["branch"] == {"hits": 2, "total": 2}
    assert ideal["without_ideal"] == 0


def test_the_ideal_tag_of_an_unseen_event_is_measured_against_the_hidden_name(
    make_client, collection: Collection
) -> None:
    add_unseen_collection(collection)
    handler = fake_model_server(
        lm_studio=[
            lm_studio_model("um-modelo", "loaded"),
            lm_studio_model(EMBEDDING_MODEL, "not-loaded", "embeddings"),
        ],
        chat=unseen_chat,
        embeddings=embeddings_of({"Festa de Maria": [1.0, 0.0], "Aniversário": [1.0, 1.0]}),
    )
    client = make_client(handler)

    start(client, size=50)
    wait_for_job(client)

    run_id = client.get(RUNS).json()[0]["id"]
    ideals = {group.hidden_tag: group.ideal_tag for group in groups_of(client, run_id)}
    assert ideals[ANIVERSARIO_PATH] == "Evento/Festa de Maria"
    quality = run_report(client, run_id)["ideal"]["unseen_name"]
    assert (quality["proposed"], quality["measured"]) == (1, 1)
    assert quality["mean_similarity"] == pytest.approx(0.7071, abs=1e-4)


def test_without_an_embedding_model_the_name_is_not_measured_and_the_report_says_why(
    make_client, collection: Collection
) -> None:
    add_unseen_collection(collection)
    handler = fake_model_server(
        lm_studio=[lm_studio_model("um-modelo", "loaded")], chat=unseen_chat
    )
    client = make_client(handler)

    start(client, size=50)
    wait_for_job(client)

    report = run_report(client, client.get(RUNS).json()[0]["id"])
    quality = report["name_quality"]
    assert (quality["proposed"], quality["measured"], quality["mean_similarity"]) == (1, 0, None)
    assert quality["embedding_model"] is None
    assert quality["reason"] == "O servidor não lista nenhum modelo de embedding de texto."
    # O resto da medição segue.
    assert report["unseen"]["branch"] == {"hits": 1, "total": 1}


def test_a_failing_embedding_server_leaves_the_name_not_measured_without_failing_the_group(
    make_client, collection: Collection
) -> None:
    add_unseen_collection(collection)
    handler = fake_model_server(
        lm_studio=[lm_studio_model(EMBEDDING_MODEL, "not-loaded", "embeddings")],
        chat=unseen_chat,
        embeddings=lambda request: httpx.Response(500, text="quebrou"),
    )
    client = make_client(handler)

    start(client, size=50)
    wait_for_job(client)

    report = run_report(client, client.get(RUNS).json()[0]["id"])
    assert report["failures"]["failed"] == 0
    assert report["name_quality"]["measured"] == 0
    assert report["name_quality"]["reason"] == "O servidor não devolveu o embedding de 1 nome."


def test_a_run_from_before_the_unseen_events_opens_with_nothing_to_measure(
    make_client, collection: Collection
) -> None:
    collection.add("natal.jpg", NATAL)
    database = StateDatabase()
    database.open()
    with database.session() as session:
        run = EvalRun(
            created_at=utc_now(),
            base_url="http://modelo.test/v1",
            model="um-modelo",
            max_side=64,
            tag_paths=[NATAL_PATH],
            branches=["Evento"],
            requested_size=5,
            seed=1,
            mosaic_size=9,
            use_calendar=True,
            events_branch=None,
            similar_photos=False,
        )
        session.add(run)
        session.flush()
        group = EvalGroup(
            run_id=run.id, calendar=[], status="done", group_tag=NATAL_PATH, seconds=1.0, calls=1
        )
        session.add(group)
        session.flush()
        session.add(
            EvalItem(
                group_id=group.id,
                digikam_image_id=1,
                path=str(collection.library / "natal.jpg"),
                true_tags=[NATAL_PATH],
            )
        )
        session.commit()
        run_id = run.id
    database.close()
    client = make_client(lambda request: reply(NATAL_PATH))

    report = run_report(client, run_id)

    assert report["levels"]["exact"] == {"hits": 1, "total": 1}
    assert report["unseen"]["groups"] == 0
    assert report["name_quality"] == {
        "proposed": 0,
        "measured": 0,
        "mean_similarity": None,
        "embedding_model": None,
        "reason": None,
    }


# --- as fotos parecidas na rodada -----------------------------------------------------------


def add_neighbors_collection(collection: Collection) -> datetime:
    """Natal no dia do grupo e Comida trinta dias depois: para o grupo do Natal só a Comida está
    fora do evento."""
    collection.save_config(events_branch="Evento")
    day = datetime(2024, 6, 1, 10, 0)
    collection.add("natal.jpg", NATAL, at=day)
    for number in range(3):
        collection.add(f"comida{number}.jpg", COMIDA, at=day + timedelta(days=30, minutes=number))
    return day


def run_with_similar_photos(client: TestClient) -> dict[str, Any]:
    start(client, size=50, use_calendar=False)
    wait_for_job(client)
    return client.get(RUNS).json()[0]


def test_the_round_votes_with_the_photos_outside_the_event_of_each_group(
    make_client, collection: Collection
) -> None:
    add_neighbors_collection(collection)
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return reply(NATAL_PATH)

    client = make_client(handler, embedder_loader=FakeEmbedderLoader())
    info = run_with_similar_photos(client)

    # A rodada diz que usou as fotos parecidas e quantas fotos o índice tinha (as 4 com arquivo).
    assert (info["similar_photos"], info["index_photos"], info["similar_note"]) == (True, 4, None)
    run_id = info["id"]
    natal_group_id = next(
        item.group_id for item in items_of(client, run_id) if item.path.endswith("natal.jpg")
    )
    natal = next(group for group in groups_of(client, run_id) if group.id == natal_group_id)
    # O evento do grupo e as fotos dele ficam fora do voto: o Natal não vira candidato dele.
    assert natal.candidates is not None
    assert [candidate["tag"] for candidate in natal.candidates] == [COMIDA_PATH]
    assert (
        "3 de 3 fotos parecidas têm esta tag" in cast(list[str], natal.candidates[0]["reasons"])[0]
    )


def test_a_round_with_the_similar_photos_off_does_not_touch_the_embedding_model(
    make_client, collection: Collection
) -> None:
    add_neighbors_collection(collection)
    config = AppConfig(
        digikam=DigikamConfig(database=str(collection.database)),
        paths=PathsConfig(inbox=str(collection.inbox), library=str(collection.library)),
        model=ModelConfig(base_url="http://modelo.test/v1", name="um-modelo", max_side=64),
        classification=ClassificationConfig(events_branch="Evento", similar_photos=False),
    )
    save_config(config)
    embedder = FakeEmbedder()

    client = make_client(
        lambda request: reply(NATAL_PATH), embedder_loader=FakeEmbedderLoader(embedder)
    )
    info = run_with_similar_photos(client)

    assert (info["similar_photos"], info["index_photos"], info["similar_note"]) == (
        False,
        None,
        None,
    )
    assert embedder.embedded == []
    assert all(group.candidates in (None, []) for group in groups_of(client, info["id"]))


def test_a_round_whose_model_does_not_download_goes_on_without_the_signal_and_says_why(
    make_client, collection: Collection
) -> None:
    add_neighbors_collection(collection)
    client = make_client(
        lambda request: reply(NATAL_PATH),
        embedder_loader=FakeEmbedderLoader(error="sem conexão"),
    )

    info = run_with_similar_photos(client)

    assert info["status"] == "done"
    assert (info["similar_photos"], info["index_photos"]) == (True, None)
    assert (
        info["similar_note"]
        == "Fotos parecidas indisponíveis: sem conexão. O trabalho seguiu sem esse sinal."
    )
    assert all(group.status == "done" for group in groups_of(client, info["id"]))


def test_the_group_that_asks_for_attention_is_stored_with_the_reason_and_counted_in_the_report(
    make_client, collection: Collection
) -> None:
    add_neighbors_collection(collection)
    client = make_client(
        lambda request: reply(NATAL_PATH, confidence="low"),
        embedder_loader=FakeEmbedderLoader(),
    )

    info = run_with_similar_photos(client)

    groups = groups_of(client, info["id"])
    reasons = [group.attention or "" for group in groups]
    assert all(reason.startswith("O modelo tem pouca confiança") for reason in reasons)
    # O grupo do Natal ainda contradiz o voto das fotos parecidas, que apontam a Comida.
    assert any("apontam para Conteúdo/Comida" in (group.attention or "") for group in groups)
    report = client.get(f"{RUNS}/{info['id']}").json()["report"]
    assert report["attention"]["groups"] == {"hits": len(groups), "total": len(groups)}
    assert report["attention"]["unflagged_exact"]["total"] == 0


# --- o corte do agrupamento pela imagem -----------------------------------------------------

CUTOFFS = "/api/evaluation/grouping-cutoffs"


def seed_cutoff_run(
    database: StateDatabase, scenes: list[tuple[str, str, np.ndarray | None]]
) -> None:
    """Uma rodada com um grupo pelo tempo; cada cena é (caminho, tag verdadeira, vetor da
    Biblioteca)."""
    with database.session() as session:
        run = EvalRun(
            created_at=utc_now(),
            base_url="http://modelo.test/v1",
            model="um-modelo",
            max_side=64,
            tag_paths=[NATAL_PATH, COMIDA_PATH],
            branches=["Evento"],
            requested_size=1,
            seed=1,
            mosaic_size=9,
            use_calendar=True,
            events_branch=None,
            embedding_model=None,
            similar_photos=True,
            index_photos=None,
            similar_note=None,
        )
        session.add(run)
        session.flush()
        group = EvalGroup(
            run_id=run.id,
            starts_at=FIRST_DAY,
            ends_at=FIRST_DAY,
            calendar=[],
            status="done",
        )
        session.add(group)
        session.flush()
        for number, (path, tag, vector) in enumerate(scenes):
            session.add(
                EvalItem(
                    group_id=group.id,
                    digikam_image_id=number,
                    path=path,
                    true_tags=[tag],
                )
            )
            if vector is not None:
                session.add(
                    PhotoVector(
                        path=path,
                        size=1,
                        mtime_ns=1,
                        model=IMAGE_EMBEDDING_MODEL,
                        vector=vector.astype(np.float32).tobytes(),
                        tags=[tag],
                    )
                )
        group.group_tag = NATAL_PATH
        session.commit()


def test_the_cutoff_measure_says_when_there_is_no_run(make_client, collection: Collection) -> None:
    client = make_client()

    body = client.get(CUTOFFS).json()

    assert body["rows"] == [] and body["run_id"] is None
    assert "rode uma" in body["reason"]


def test_the_cutoff_measure_says_when_the_library_has_no_vectors(
    make_client, collection: Collection
) -> None:
    client = make_client()
    seed_cutoff_run(
        database_of(client), [("a.jpg", NATAL_PATH, None), ("b.jpg", COMIDA_PATH, None)]
    )

    body = client.get(CUTOFFS).json()

    assert body["rows"] == [] and body["media"] == 2 and body["with_vector"] == 0
    assert "vetores" in body["reason"]


def test_the_cutoff_measure_splits_the_time_groups_with_the_same_rule_as_the_input(
    make_client, collection: Collection
) -> None:
    client = make_client()
    red, blue = np.array([1.0, 0.0]), np.array([0.0, 1.0])
    seed_cutoff_run(
        database_of(client),
        [
            ("a.jpg", NATAL_PATH, red),
            ("b.jpg", COMIDA_PATH, blue),
            ("c.jpg", NATAL_PATH, red),
            ("d.jpg", COMIDA_PATH, blue),
        ],
    )

    body = client.get(CUTOFFS).json()

    assert body["reason"] is None and (body["media"], body["with_vector"]) == (4, 4)
    rows = {row["cutoff"]: row for row in body["rows"]}
    # Só pelo tempo o grupo tem de escolher uma tag: 2 de 4 mídias; com o corte, cada cena acerta.
    assert (rows[None]["ceiling"], rows[None]["groups"]) == ({"hits": 2, "total": 4}, 1)
    assert (rows[0.25]["ceiling"], rows[0.25]["groups"]) == ({"hits": 4, "total": 4}, 2)
    assert [row["cutoff"] for row in body["rows"] if row["is_default"]] == [0.25]
