import json
import threading
from pathlib import Path
from urllib.parse import quote

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.config import AppConfig, DigikamConfig, ModelConfig, PathsConfig, save_config
from backend.digikam.db import read_library
from backend.evaluation.models import EvalItem, EvalRun
from backend.evaluation.service import candidates_from_library, create_run, make_work
from backend.jobs import Job
from backend.llm import NONE_OF_THESE
from backend.state import StateDatabase, utc_now
from helpers import (
    ORIGIN,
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

RUNS = "/api/evaluation/runs"
NATAL, COMIDA, ANA, INTERNAL = 2, 4, 6, 8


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
        with digikam_connection(self.database) as connection:
            add_tag(connection, 1, 0, "Evento")
            add_tag(connection, NATAL, 1, "Natal")
            add_tag(connection, 3, 0, "Conteúdo")
            add_tag(connection, COMIDA, 3, "Comida")
            add_tag(connection, 5, 0, "Pessoas")
            add_tag(connection, ANA, 5, "Ana", "person")
            add_tag(connection, 7, 0, "_Interno_", "internalTag")
            add_tag(connection, INTERNAL, 7, "Cor")
            add_root(
                connection, 1, f"volumeid:?path={quote(self.library.as_posix(), safe='/:')}", ""
            )
            add_album(connection, 1, 1, "/")

    def add(self, name: str, *tag_ids: int, file: bool = True, category: int = 1) -> int:
        image_id = self._next_id
        self._next_id += 1
        with digikam_connection(self.database) as connection:
            add_image(connection, image_id, 1, name, *tag_ids, category=category)
        if file:
            (self.library / name).write_bytes(image_bytes((80, 60)))
        return image_id

    def save_config(self, *, model: str = "um-modelo") -> None:
        save_config(
            AppConfig(
                digikam=DigikamConfig(database=str(self.database)),
                paths=PathsConfig(inbox=str(self.inbox), library=str(self.library)),
                model=ModelConfig(
                    base_url="http://modelo.test/v1",
                    name=model,
                    max_side=64,
                    prompt="Escolha as tags.",
                    timeout_seconds=7,
                ),
            )
        )


@pytest.fixture
def collection(app_dirs: Path) -> Collection:
    collection = Collection(app_dirs)
    collection.save_config()
    return collection


def reply(tags: list[str], description: str = "Uma foto.") -> httpx.Response:
    content = json.dumps({"tags": tags, "descricao": description}, ensure_ascii=False)
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def start(client: TestClient, size: int = 200) -> httpx.Response:
    return client.post(RUNS, json={"sample_size": size}, headers=ORIGIN)


def wait_for_job(client: TestClient) -> None:
    client.app.state.jobs.wait(10)  # type: ignore[attr-defined]


def items_of(client: TestClient, run_id: int) -> list[EvalItem]:
    database: StateDatabase = client.app.state.database  # type: ignore[attr-defined]
    with database.session() as session:
        return list(session.query(EvalItem).where(EvalItem.run_id == run_id).order_by(EvalItem.id))


# --- o acervo vira dois grupos --------------------------------------------------------------


def test_the_candidates_are_the_visible_photos_on_disk_in_the_main_or_people_only_group(
    collection: Collection,
) -> None:
    natal = collection.add("natal.jpg", NATAL)
    misto = collection.add("misto.jpg", NATAL, ANA, COMIDA)
    ana = collection.add("ana.jpg", ANA)
    collection.add("sem_tag.jpg")
    collection.add("interna.jpg", INTERNAL)
    collection.add("sumiu.jpg", NATAL, file=False)
    collection.add("video.mp4", NATAL, category=2)

    candidates, paths = candidates_from_library(read_library(collection.database, drives=dict))

    groups = {candidate.image_id: candidate.group for candidate in candidates}
    assert groups == {natal: "main", misto: "main", ana: "people_only"}
    assert {c.image_id: c.tags for c in candidates}[misto] == ("Conteúdo/Comida", "Evento/Natal")
    assert paths[natal] == collection.library / "natal.jpg"


# --- criar e rodar a rodada -----------------------------------------------------------------


def test_the_run_stores_what_explains_it_and_each_item_gets_the_result(
    make_client, collection: Collection
) -> None:
    for number in range(3):
        collection.add(f"natal{number}.jpg", NATAL)
    collection.add("ana.jpg", ANA)
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return reply(["Evento/Natal"])

    client = make_client(handler)
    response = start(client, size=50)
    wait_for_job(client)

    assert response.status_code == 200
    info = client.get(RUNS).json()[0]
    assert (info["status"], info["processed"], info["total"]) == ("done", 4, 4)
    assert (info["model"], info["max_side"], info["requested_size"]) == ("um-modelo", 64, 50)
    assert info["prompt"] == "Escolha as tags."
    assert len(seen) == 4

    items = items_of(client, info["id"])
    assert {item.item_group for item in items} == {"main", "people_only"}
    assert all(item.status == "done" and item.suggested_tags == ["Evento/Natal"] for item in items)
    assert all(item.seconds is not None for item in items)
    # A resposta certa fica no banco e não vai ao modelo.
    sent = json.loads(seen[0].content)["messages"][0]["content"][0]["text"]
    assert sent.startswith("Escolha as tags.\n\nTags:\n")


def test_the_run_stores_the_resolved_model_name_not_the_empty_string(
    make_client, collection: Collection
) -> None:
    collection.save_config(model="")
    collection.add("natal.jpg", NATAL)
    requests: list[httpx.Request] = []
    handler = fake_model_server(
        lm_studio=[lm_studio_model("carregado", "loaded")],
        chat=lambda request: reply(["Evento/Natal"]),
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
        return reply(["Evento/Natal"])

    client = make_client(handler)
    holder["client"] = client
    start(client, size=50)
    wait_for_job(client)
    run_id = client.get(RUNS).json()[0]["id"]

    # A árvore e a configuração mudam depois da parada.
    with digikam_connection(collection.database) as connection:
        add_tag(connection, 9, 1, "Aniversário")
    collection.save_config(model="outro-modelo")
    response = client.post(f"{RUNS}/{run_id}/resume", headers=ORIGIN)
    wait_for_job(client)

    assert response.status_code == 200
    bodies = [json.loads(request.content) for request in seen]
    assert {body["model"] for body in bodies} == {"um-modelo"}
    for body in bodies:
        schema = body["response_format"]["json_schema"]["schema"]
        assert "Evento/Aniversário" not in schema["properties"]["tags"]["items"]["enum"]


def test_stopping_ends_after_the_photo_in_progress_and_resuming_does_only_what_is_missing(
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
        return reply(["Evento/Natal"])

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
    # A primeira foto não volta ao modelo: 1 da primeira passada e 3 da retomada.
    assert len(calls) == 4


def test_each_result_is_in_the_database_before_the_next_photo_starts(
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
            done = sum(item.status == "done" for item in items_of(client, runs[0]["id"]))
            done_when_each_call_started.append(done)
        return reply(["Evento/Natal"])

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
        return reply(["Evento/Natal"])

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
    assert finished[0]["stop_reason"] == "A rodada já processou todas as fotos."


def test_a_missing_file_is_marked_and_stays_out_of_the_counts(
    make_client, collection: Collection
) -> None:
    collection.add("natal.jpg", NATAL)
    collection.add("vai_sumir.jpg", NATAL)

    def handler(request: httpx.Request) -> httpx.Response:
        return reply(["Evento/Natal"])

    client = make_client(handler)
    # A rodada nasce sem iniciar o trabalho: o arquivo some entre o sorteio e a classificação.
    library = read_library(collection.database, drives=dict)
    database: StateDatabase = client.app.state.database  # type: ignore[attr-defined]
    with database.session() as session:
        run = create_run(session, AppConfig(), library, 10, model="m")
        run_id = run.id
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

    report = client.get(f"{RUNS}/{run_id}").json()["report"]
    assert report["missing"] == 1
    assert report["groups"]["total"] == 1
    assert report["failures"]["failed"] == 0


def test_a_file_that_is_not_an_image_fails_without_calling_the_model(
    make_client, collection: Collection
) -> None:
    collection.add("quebrada.jpg", NATAL)
    (collection.library / "quebrada.jpg").write_bytes(b"isto nao e uma imagem")
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return reply(["Evento/Natal"])

    client = make_client(handler)
    start(client)
    wait_for_job(client)

    (item,) = items_of(client, client.get(RUNS).json()[0]["id"])
    assert item.status == "failed"
    assert item.failure_reason == "Não foi possível abrir o arquivo como imagem."
    assert item.raw_text is None
    assert calls == []


def test_a_model_failure_is_recorded_with_the_reason_and_the_raw_text(
    make_client, collection: Collection
) -> None:
    collection.add("natal.jpg", NATAL)
    client = make_client(lambda request: httpx.Response(500, text="quebrou"))

    start(client)
    wait_for_job(client)

    (item,) = items_of(client, client.get(RUNS).json()[0]["id"])
    assert (item.status, item.failure_reason, item.raw_text) == (
        "failed",
        "erro HTTP 500",
        "quebrou",
    )


# --- relatório e rotas ----------------------------------------------------------------------


def test_the_report_route_has_the_groups_and_the_projection_from_the_inbox_now(
    make_client, collection: Collection
) -> None:
    collection.add("natal.jpg", NATAL)
    collection.add("comida.jpg", COMIDA)
    (collection.inbox / "viagem").mkdir()
    for name in ("a.jpg", "viagem/b.HEIC", "viagem/c.png"):
        (collection.inbox / name).write_bytes(b"x")
    (collection.inbox / "video.mp4").write_bytes(b"x")

    def handler(request: httpx.Request) -> httpx.Response:
        return reply(["Evento/Natal"])

    client = make_client(handler)
    start(client)
    wait_for_job(client)
    run_id = client.get(RUNS).json()[0]["id"]

    body = client.get(f"{RUNS}/{run_id}").json()

    assert body["run"]["id"] == run_id
    groups = body["report"]["groups"]
    assert (groups["total"], groups["correct"], groups["wrong_tag"]) == (2, 1, 1)
    assert body["report"]["timing"]["inbox_photos"] == 3
    assert body["report"]["timing"]["projected_hours"] > 0
    assert body["run"]["correct"] == 1


def test_a_stopped_run_has_the_partial_report(make_client, collection: Collection) -> None:
    for number in range(3):
        collection.add(f"natal{number}.jpg", NATAL)
    holder: dict[str, TestClient] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        holder["client"].app.state.jobs.request_stop()  # type: ignore[attr-defined]
        return reply(["Evento/Natal"])

    client = make_client(handler)
    holder["client"] = client
    start(client)
    wait_for_job(client)

    report = client.get(f"{RUNS}/{client.get(RUNS).json()[0]['id']}").json()["report"]
    assert (report["groups"]["total"], report["pending"]) == (1, 2)


def test_unknown_run_is_404_and_resuming_a_finished_run_has_nothing_to_do(
    make_client, collection: Collection
) -> None:
    collection.add("natal.jpg", NATAL)
    client = make_client(lambda request: reply([NONE_OF_THESE]))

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
        "A rodada já processou todas as fotos.",
    )


def test_without_photos_with_tags_the_run_is_refused(make_client, collection: Collection) -> None:
    collection.add("sem_tag.jpg")
    client = make_client(lambda request: reply([NONE_OF_THESE]))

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
            prompt="Escolha as tags.",
            max_side=64,
            tag_paths=["Evento", "Evento/Natal"],
            requested_size=5,
            seed=1,
        )
        session.add(run)
        session.flush()
        session.add(
            EvalItem(
                run_id=run.id,
                digikam_image_id=1,
                path=str(collection.library / "natal.jpg"),
                item_group="main",
                true_tags=["Evento/Natal"],
                status="pending",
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

    client = make_client(lambda request: reply(["Evento/Natal"]))

    assert client.get("/api/jobs/current").json() is None
    (info,) = client.get(RUNS).json()
    assert info["status"] == "interrupted"

    resumed = client.post(f"{RUNS}/{info['id']}/resume", headers=ORIGIN)
    wait_for_job(client)
    assert resumed.status_code == 200
    assert client.get(RUNS).json()[0]["status"] == "done"
