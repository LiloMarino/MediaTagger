import json
import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from backend.classification.models import ClassificationResult
from backend.classification.service import next_stop_time, plan_classification
from backend.config import (
    AppConfig,
    ClassificationConfig,
    DigikamConfig,
    ModelConfig,
    PathsConfig,
    load_config,
    save_config,
)
from backend.inventory.models import DuplicateMark, InventoryItem, KeptDuplicate
from backend.jobs import Job, JobRunner
from backend.llm import NONE_OF_THESE
from backend.state import StateDatabase
from helpers import (
    ORIGIN,
    add_tag,
    blocked_until,
    create_digikam_db,
    digikam_connection,
    fake_model_server,
    image_bytes,
    lm_studio_model,
    start_job,
)

RUN = "/api/classification/run"
SUMMARY = "/api/classification/summary"
FAILURES = "/api/classification/failures"
NATAL = "Evento/Natal"

Handler = Callable[[httpx.Request], httpx.Response]


class Inbox:
    """Uma entrada sintética: fotos de verdade numa pasta temporária, registradas no inventário
    com o hash de conteúdo que o teste escolhe."""

    def __init__(self, root: Path) -> None:
        self.folder = root / "Entrada"
        self.folder.mkdir()
        self.digikam = create_digikam_db(root / "digikam4.db")
        with digikam_connection(self.digikam) as connection:
            add_tag(connection, 1, 0, "Evento")
            add_tag(connection, 2, 1, "Natal")
        self._counter = 0

    def save_config(self, *, digikam: bool = True, model: str = "um-modelo") -> None:
        save_config(
            AppConfig(
                digikam=DigikamConfig(database=str(self.digikam) if digikam else ""),
                paths=PathsConfig(inbox=str(self.folder)),
                model=ModelConfig(
                    base_url="http://modelo.test/v1",
                    name=model,
                    max_side=64,
                    prompt="Escolha as tags.",
                    timeout_seconds=7,
                ),
            )
        )

    def add(
        self,
        database: StateDatabase,
        name: str,
        *,
        kind: str = "photo",
        content_hash: str | None = "",
        missing: bool = False,
        failure_reason: str | None = None,
    ) -> int:
        self._counter += 1
        if content_hash == "":
            content_hash = f"hash-{self._counter}"
        path = self.folder / name
        path.write_bytes(image_bytes((80, 60)))
        with database.session() as session:
            item = InventoryItem(
                path=str(path),
                size=1,
                mtime_ns=1,
                kind=kind,
                content_hash=content_hash,
                has_thumbnail=False,
                failure_reason=failure_reason,
                missing=missing,
            )
            session.add(item)
            session.commit()
            return item.id


@pytest.fixture
def inbox(app_dirs: Path) -> Inbox:
    inbox = Inbox(app_dirs)
    inbox.save_config()
    return inbox


def reply(tags: list[str], description: str = "Uma foto.") -> httpx.Response:
    content = json.dumps({"tags": tags, "descricao": description}, ensure_ascii=False)
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def database_of(client: TestClient) -> StateDatabase:
    return client.app.state.database  # type: ignore[attr-defined]


def wait_for_job(client: TestClient) -> None:
    client.app.state.jobs.wait(10)  # type: ignore[attr-defined]


def start(client: TestClient, **body: object) -> httpx.Response:
    return client.post(RUN, json=body, headers=ORIGIN)


def results(client: TestClient) -> dict[str, ClassificationResult]:
    """As respostas guardadas pelo nome do arquivo."""
    with database_of(client).session() as session:
        rows = session.query(ClassificationResult, InventoryItem.path).join(
            InventoryItem, InventoryItem.id == ClassificationResult.item_id
        )
        return {Path(path).name: result for result, path in rows}


def last_job(client: TestClient) -> Job:
    with database_of(client).session() as session:
        job = session.query(Job).order_by(Job.id.desc()).first()
        assert job is not None
        return job


# --- a fila ---------------------------------------------------------------------------------


def test_the_queue_skips_marked_duplicates_failed_files_videos_and_missing_but_keeps_kept_ones(
    make_client, inbox: Inbox
) -> None:
    client = make_client()
    database = database_of(client)
    plain = inbox.add(database, "comum.jpg")
    marked = inbox.add(database, "marcada.jpg")
    inbox.add(database, "nao_abre.jpg", failure_reason="Não abriu.", content_hash=None)
    inbox.add(database, "sem_hash.jpg", content_hash=None)
    inbox.add(database, "filme.mp4", kind="video")
    inbox.add(database, "sumiu.jpg", missing=True)
    kept = inbox.add(database, "mantida.jpg")
    with database.session() as session:
        session.add(
            DuplicateMark(
                item_id=marked,
                original_path="x",
                original_location="library",
                kind="exact",
                distance=0,
            )
        )
        session.add(KeptDuplicate(item_id=kept, content_hash="hash-7"))
        session.commit()

        plan = plan_classification(session)

    assert sorted(plan.queue) == sorted([plain, kept])
    assert (plan.total, plan.done) == (2, 0)


def test_a_photo_whose_content_changes_returns_to_the_queue(make_client, inbox: Inbox) -> None:
    client = make_client(lambda request: reply([NATAL]))
    database = database_of(client)
    inbox.add(database, "a.jpg")
    start(client)
    wait_for_job(client)
    assert client.get(SUMMARY).json()["waiting"] == 0

    with database.session() as session:
        item = session.query(InventoryItem).one()
        item.content_hash = "outro-conteudo"
        session.commit()
    assert client.get(SUMMARY).json()["waiting"] == 1

    start(client)
    wait_for_job(client)

    stored = results(client)["a.jpg"]
    assert stored.content_hash == "outro-conteudo"
    assert client.get(SUMMARY).json()["waiting"] == 0
    # A linha foi refeita, não duplicada.
    assert len(results(client)) == 1


# --- o modelo do lote -----------------------------------------------------------------------


def test_the_batch_resolves_the_loaded_model_once_and_stores_its_name(
    make_client, inbox: Inbox
) -> None:
    inbox.save_config(model="")
    requests: list[httpx.Request] = []
    handler = fake_model_server(
        lm_studio=[lm_studio_model("carregado", "loaded")],
        chat=lambda request: reply([NATAL]),
        requests=requests,
    )
    client = make_client(handler)
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        inbox.add(database_of(client), name)

    start(client)
    wait_for_job(client)

    paths = [request.url.path for request in requests]
    assert paths.count("/api/v0/models") == 1
    assert paths.count("/v1/chat/completions") == 3
    assert {json.loads(r.content)["model"] for r in requests if r.method == "POST"} == {"carregado"}
    assert {stored.model for stored in results(client).values()} == {"carregado"}


def test_the_batch_does_not_start_when_no_model_is_loaded(make_client, inbox: Inbox) -> None:
    inbox.save_config(model="")
    client = make_client(fake_model_server(lm_studio=[lm_studio_model("a", "not-loaded")]))
    inbox.add(database_of(client), "a.jpg")

    response = start(client)

    assert response.status_code == 400
    assert "Carregue um modelo de visão no servidor" in response.json()["detail"]
    assert results(client) == {}


def test_a_pinned_model_is_used_even_with_another_one_loaded(make_client, inbox: Inbox) -> None:
    inbox.save_config(model="fixado")
    requests: list[httpx.Request] = []
    handler = fake_model_server(
        lm_studio=[lm_studio_model("carregado", "loaded")],
        chat=lambda request: reply([NATAL]),
        requests=requests,
    )
    client = make_client(handler)
    inbox.add(database_of(client), "a.jpg")

    start(client)
    wait_for_job(client)

    assert not any(request.url.path == "/api/v0/models" for request in requests)
    assert {stored.model for stored in results(client).values()} == {"fixado"}


# --- gravar cada resposta -------------------------------------------------------------------


def test_each_answer_is_stored_before_the_next_call_and_the_session_is_free_during_it(
    make_client, inbox: Inbox
) -> None:
    holder: dict[str, TestClient] = {}
    stored_at_each_call: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        client = holder["client"]
        stored_at_each_call.append(len(results(client)))
        # Uma escrita no meio da chamada ao modelo passa: o trabalho não segura a sessão.
        with database_of(client).session() as session:
            session.execute(update(InventoryItem).values(size=2))
            session.commit()
        return reply(
            [
                NATAL,
            ],
            "Uma árvore.",
        )

    client = make_client(handler)
    holder["client"] = client
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        inbox.add(database_of(client), name)

    response = start(client)
    wait_for_job(client)

    assert response.status_code == 200
    assert stored_at_each_call == [0, 1, 2]
    stored = results(client)["a.jpg"]
    assert (stored.status, stored.suggested_tags, stored.description) == (
        "suggestion",
        [NATAL],
        "Uma árvore.",
    )
    assert stored.model == "um-modelo"
    assert last_job(client).status == "done"


def test_stopping_keeps_what_was_answered_and_running_again_continues_from_there(
    make_client, inbox: Inbox
) -> None:
    holder: dict[str, TestClient] = {}
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append("call")
        if len(calls) == 1:
            holder["client"].post("/api/jobs/stop", headers=ORIGIN)
        return reply([NATAL])

    client = make_client(handler)
    holder["client"] = client
    for number in range(4):
        inbox.add(database_of(client), f"foto{number}.jpg")

    start(client)
    wait_for_job(client)

    job = last_job(client)
    assert (job.status, job.done, job.total, job.stop_reason) == ("stopped", 1, 4, None)
    assert len(results(client)) == 1

    start(client)
    wait_for_job(client)

    job = last_job(client)
    assert (job.status, job.done, job.total) == ("done", 4, 4)
    # A primeira foto não volta ao modelo: 1 da primeira passada e 3 da segunda.
    assert len(calls) == 4


# --- resposta inválida e nova tentativa -----------------------------------------------------


def test_an_invalid_answer_is_recorded_as_a_failure_with_the_reason_and_the_raw_text(
    make_client, inbox: Inbox
) -> None:
    answers = iter([reply(["Tag/Que/Não/Existe"]), reply([NATAL])])
    client = make_client(lambda request: next(answers))
    inbox.add(database_of(client), "a.jpg")
    inbox.add(database_of(client), "b.jpg")

    start(client)
    wait_for_job(client)

    stored = results(client)
    assert stored["a.jpg"].status == "failure"
    assert stored["a.jpg"].failure_reason
    assert "Tag/Que/Não/Existe" in (stored["a.jpg"].raw_text or "")
    assert stored["a.jpg"].suggested_tags == []
    assert stored["b.jpg"].status == "suggestion"
    summary = client.get(SUMMARY).json()
    assert (summary["failed"], summary["suggestion"], summary["waiting"]) == (1, 1, 0)
    failures = client.get(FAILURES).json()
    assert [f["relative_path"] for f in failures] == ["a.jpg"]
    assert failures[0]["reason"] == stored["a.jpg"].failure_reason


def test_a_failure_counts_as_answered_and_only_retrying_failures_sends_it_back(
    make_client, inbox: Inbox
) -> None:
    answers = iter([reply(["Tag/Que/Não/Existe"]), reply([NATAL])])
    client = make_client(lambda request: next(answers))
    inbox.add(database_of(client), "a.jpg")

    start(client)
    wait_for_job(client)
    assert client.get(SUMMARY).json()["waiting"] == 0
    assert start(client).json()["status"] == "done"
    assert results(client)["a.jpg"].status == "failure"

    response = start(client, retry_failures=True)
    wait_for_job(client)

    assert response.status_code == 200
    assert results(client)["a.jpg"].status == "suggestion"
    assert client.get(FAILURES).json() == []


# --- servidor do modelo com problema -------------------------------------------------------


def test_a_connection_error_stops_the_job_without_storing_anything_and_resuming_continues_there(
    make_client, inbox: Inbox
) -> None:
    server_up = {"value": False}
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append("call")
        if not server_up["value"]:
            raise httpx.ConnectError("recusada", request=request)
        return reply([NATAL])

    client = make_client(handler)
    for number in range(3):
        inbox.add(database_of(client), f"foto{number}.jpg")

    start(client)
    wait_for_job(client)

    job = last_job(client)
    assert (job.status, job.done, job.total) == ("stopped", 0, 3)
    assert job.stop_reason == (
        "O servidor do modelo não respondeu: Não foi possível conectar ao servidor do modelo. "
        "A foto em curso continua na fila."
    )
    assert len(calls) == 1
    assert results(client) == {}
    assert client.get(SUMMARY).json()["waiting"] == 3

    server_up["value"] = True
    start(client)
    wait_for_job(client)

    job = last_job(client)
    assert (job.status, job.done, job.total) == ("done", 3, 3)
    assert len(results(client)) == 3


def test_three_http_errors_in_a_row_are_stored_and_stop_the_job(make_client, inbox: Inbox) -> None:
    client = make_client(lambda request: httpx.Response(500, text="falha interna"))
    for number in range(5):
        inbox.add(database_of(client), f"foto{number}.jpg")

    start(client)
    wait_for_job(client)

    job = last_job(client)
    assert (job.status, job.done, job.total) == ("stopped", 3, 5)
    assert job.stop_reason is not None
    assert "parece com problema" in job.stop_reason
    assert "erro HTTP 500" in job.stop_reason
    stored = results(client)
    assert len(stored) == 3
    assert {row.status for row in stored.values()} == {"failure"}
    assert {row.failure_reason for row in stored.values()} == {"erro HTTP 500"}


def test_timeouts_count_with_http_errors_toward_the_server_trouble_stop(
    make_client, inbox: Inbox
) -> None:
    answers = iter([httpx.Response(503, text="ocupado"), None, None])

    def handler(request: httpx.Request) -> httpx.Response:
        answer = next(answers)
        if answer is None:
            raise httpx.ReadTimeout("demorou", request=request)
        return answer

    client = make_client(handler)
    for number in range(4):
        inbox.add(database_of(client), f"foto{number}.jpg")

    start(client)
    wait_for_job(client)

    job = last_job(client)
    assert (job.status, job.done) == ("stopped", 3)
    assert job.stop_reason is not None
    assert "tempo esgotado" in job.stop_reason


def test_http_errors_between_successes_do_not_stop_the_job(make_client, inbox: Inbox) -> None:
    answers = iter(
        [
            httpx.Response(500, text="x"),
            httpx.Response(500, text="x"),
            reply([NATAL]),
            httpx.Response(500, text="x"),
            httpx.Response(500, text="x"),
            reply([NATAL]),
        ]
    )
    client = make_client(lambda request: next(answers))
    for number in range(6):
        inbox.add(database_of(client), f"foto{number}.jpg")

    start(client)
    wait_for_job(client)

    job = last_job(client)
    assert (job.status, job.done, job.total, job.stop_reason) == ("done", 6, 6, None)
    assert len(results(client)) == 6


def test_a_photo_that_does_not_open_is_recorded_as_a_failure(make_client, inbox: Inbox) -> None:
    client = make_client(lambda request: reply([NATAL]))
    item_id = inbox.add(database_of(client), "a.jpg")
    with database_of(client).session() as session:
        item = session.get(InventoryItem, item_id)
        assert item is not None
        Path(item.path).write_bytes(b"nao e imagem")

    start(client)
    wait_for_job(client)

    stored = results(client)["a.jpg"]
    assert stored.status == "failure"
    assert stored.failure_reason == "Não foi possível abrir o arquivo como imagem."


def test_none_of_these_is_its_own_status_with_no_tags(make_client, inbox: Inbox) -> None:
    client = make_client(lambda request: reply([NONE_OF_THESE], "Uma parede."))
    inbox.add(database_of(client), "a.jpg")

    start(client)
    wait_for_job(client)

    stored = results(client)["a.jpg"]
    assert (stored.status, stored.suggested_tags, stored.description) == (
        "none_of_these",
        [],
        "Uma parede.",
    )
    assert client.get(SUMMARY).json()["none_of_these"] == 1


# --- limites --------------------------------------------------------------------------------


def test_the_media_limit_stops_the_job_as_stopped_with_the_reason(
    make_client, inbox: Inbox
) -> None:
    client = make_client(lambda request: reply([NATAL]))
    for number in range(4):
        inbox.add(database_of(client), f"foto{number}.jpg")

    response = start(client, max_items=2)
    wait_for_job(client)

    assert response.status_code == 200
    job = last_job(client)
    assert (job.status, job.done, job.total) == ("stopped", 2, 4)
    assert job.stop_reason == "Chegou no limite de 2 mídias."
    assert len(results(client)) == 2
    assert client.get(SUMMARY).json()["last_job"]["stop_reason"] == job.stop_reason


def test_a_media_limit_equal_to_what_is_left_ends_the_job_as_done(
    make_client, inbox: Inbox
) -> None:
    client = make_client(lambda request: reply([NATAL]))
    for number in range(2):
        inbox.add(database_of(client), f"foto{number}.jpg")

    start(client, max_items=2)
    wait_for_job(client)

    job = last_job(client)
    assert (job.status, job.stop_reason) == ("done", None)


def test_the_time_limit_stops_the_job_when_the_clock_reaches_it(make_client, inbox: Inbox) -> None:
    now = {"value": datetime(2026, 12, 10, 23, 0)}

    def handler(request: httpx.Request) -> httpx.Response:
        # Depois da primeira foto o relógio passa das 06:00 do dia seguinte.
        now["value"] = datetime(2026, 12, 11, 6, 0)
        return reply([NATAL])

    client = make_client(handler, clock=lambda: now["value"])
    for number in range(3):
        inbox.add(database_of(client), f"foto{number}.jpg")

    start(client, stop_at="06:00")
    wait_for_job(client)

    job = last_job(client)
    assert (job.status, job.done, job.total) == ("stopped", 1, 3)
    assert job.stop_reason == "Chegou no horário de parada, 06:00."


def test_a_stop_time_already_past_today_means_tomorrow(make_client, inbox: Inbox) -> None:
    now = {"value": datetime(2026, 12, 10, 23, 0)}

    def handler(request: httpx.Request) -> httpx.Response:
        # Às 23:30 de hoje o 22:00 de amanhã ainda não chegou.
        now["value"] = datetime(2026, 12, 10, 23, 30)
        return reply([NATAL])

    client = make_client(handler, clock=lambda: now["value"])
    for number in range(3):
        inbox.add(database_of(client), f"foto{number}.jpg")

    start(client, stop_at="22:00")
    wait_for_job(client)

    assert (last_job(client).status, last_job(client).stop_reason) == ("done", None)


@pytest.mark.parametrize(
    ("stop_at", "expected"),
    [
        ("06:00", datetime(2026, 12, 11, 6, 0)),
        ("23:30", datetime(2026, 12, 10, 23, 30)),
        ("23:00", datetime(2026, 12, 11, 23, 0)),
        ("22:59", datetime(2026, 12, 11, 22, 59)),
    ],
)
def test_the_next_stop_time_is_the_next_time_the_clock_shows_it(
    stop_at: str, expected: datetime
) -> None:
    assert next_stop_time(stop_at, datetime(2026, 12, 10, 23, 0, 30)) == expected


def test_the_last_limits_used_are_saved_in_the_config(make_client, inbox: Inbox) -> None:
    client = make_client(lambda request: reply([NATAL]))
    inbox.add(database_of(client), "a.jpg")

    start(client, max_items=5, stop_at="06:30")
    wait_for_job(client)
    assert load_config().classification == ClassificationConfig(max_items=5, stop_at="06:30")

    inbox.add(database_of(client), "b.jpg")
    start(client)
    wait_for_job(client)
    assert load_config().classification == ClassificationConfig()


@pytest.mark.parametrize("body", [{"max_items": 0}, {"stop_at": "25:00"}, {"stop_at": "6h"}])
def test_invalid_limits_are_refused(make_client, inbox: Inbox, body: dict[str, object]) -> None:
    client = make_client(lambda request: reply([NATAL]))
    inbox.add(database_of(client), "a.jpg")

    assert start(client, **body).status_code == 422


# --- recusas --------------------------------------------------------------------------------


def test_without_the_digikam_database_the_run_is_refused_with_the_reason(
    make_client, inbox: Inbox
) -> None:
    inbox.save_config(digikam=False)
    client = make_client(lambda request: reply([NATAL]))
    inbox.add(database_of(client), "a.jpg")

    response = start(client)

    assert response.status_code == 400
    assert response.json()["detail"] == "Escolha o banco do digiKam na Configuração."
    assert results(client) == {}


def test_a_run_with_nothing_waiting_ends_done_with_the_reason(make_client, inbox: Inbox) -> None:
    client = make_client(lambda request: reply([NATAL]))

    response = start(client)

    job = response.json()
    assert response.status_code == 200
    assert (job["status"], job["stop_reason"]) == (
        "done",
        "Nenhuma foto nem evento espera resposta.",
    )
    assert client.get("/api/jobs").json()["recent"][0]["stop_reason"] == job["stop_reason"]


def test_a_run_while_another_job_runs_waits_in_the_queue_and_starts_by_itself(
    make_client, inbox: Inbox
) -> None:
    client = make_client(lambda request: reply([NATAL]))
    inbox.add(database_of(client), "a.jpg")
    release = threading.Event()
    jobs: JobRunner = client.app.state.jobs  # type: ignore[attr-defined]
    start_job(jobs, "inventory", None, done=0, total=1, work=blocked_until(release))

    queued = start(client).json()

    assert (queued["status"], queued["id"], queued["total"]) == ("queued", None, None)
    assert results(client) == {}
    # O que o trabalho da frente registrou depois do pedido entra na fila de fotos do lote.
    inbox.add(database_of(client), "b.jpg")
    release.set()
    wait_for_job(client)
    assert set(results(client)) == {"a.jpg", "b.jpg"}
    assert client.get("/api/jobs").json()["queued"] == []


# --- resumo ---------------------------------------------------------------------------------


def test_the_summary_counts_each_answer_and_warns_about_marked_duplicates(
    make_client, inbox: Inbox
) -> None:
    client = make_client(lambda request: reply([NATAL]))
    database = database_of(client)
    for name in ("a.jpg", "b.jpg"):
        inbox.add(database, name)
    marked = inbox.add(database, "marcada.jpg")
    with database.session() as session:
        session.add(
            DuplicateMark(
                item_id=marked,
                original_path="x",
                original_location="library",
                kind="exact",
                distance=0,
            )
        )
        session.commit()

    before = client.get(SUMMARY).json()
    assert (before["eligible"], before["waiting"], before["pending_duplicates"]) == (2, 2, 1)
    assert before["last_job"] is None

    start(client)
    wait_for_job(client)

    after = client.get(SUMMARY).json()
    assert (after["waiting"], after["suggestion"], after["failed"]) == (0, 2, 0)
    assert after["last_job"]["status"] == "done"
