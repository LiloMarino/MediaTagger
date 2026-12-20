import base64
import json
import threading
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
from typing import Any, NamedTuple, cast
from urllib.parse import quote

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select, update

from backend.classification.group_call import NO_THUMBNAIL_REASON
from backend.classification.models import ClassificationGroup, GroupMember
from backend.classification.service import next_stop_time, plan_classification, time_groups
from backend.config import (
    AppConfig,
    ClassificationConfig,
    DigikamConfig,
    ModelConfig,
    PathsConfig,
    load_config,
    save_config,
)
from backend.inventory.models import InventoryItem, KeptDuplicate
from backend.jobs import Job, JobRunner
from backend.llm import NONE_OF_THESE
from backend.similarity.models import ItemVector
from backend.state import StateDatabase
from helpers import (
    ORIGIN,
    FakeEmbedder,
    FakeEmbedderLoader,
    add_album,
    add_duplicate_mark,
    add_image,
    add_root,
    add_tag,
    blocked_until,
    create_digikam_db,
    digikam_connection,
    fake_model_server,
    group_answer,
    image_bytes,
    lm_studio_model,
    make_video,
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
            add_tag(connection, 3, 0, "Lugar")
            add_tag(connection, 4, 3, "Praia")
            add_tag(connection, 5, 1, "Aniversário")
            add_root(
                connection,
                1,
                f"volumeid:?path={quote((root / 'Biblioteca').as_posix(), safe='/:')}",
                "",
            )
            add_album(connection, 1, 1, "/")
        self._counter = 0
        self._library_images = 0

    def save_config(self, *, digikam: bool = True, model: str = "um-modelo") -> None:
        save_config(
            AppConfig(
                digikam=DigikamConfig(database=str(self.digikam) if digikam else ""),
                paths=PathsConfig(inbox=str(self.folder)),
                model=ModelConfig(
                    base_url="http://modelo.test/v1",
                    name=model,
                    max_side=64,
                    timeout_seconds=7,
                ),
            )
        )

    def add_to_library(self, tag_id: int, taken: str) -> None:
        """Uma mídia da Biblioteca com a tag e a data, para o calendário e o ramo de eventos."""
        self._library_images += 1
        with digikam_connection(self.digikam) as connection:
            add_image(
                connection,
                self._library_images,
                1,
                f"b{self._library_images}.jpg",
                tag_id,
                taken=taken,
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
        taken_at: datetime | None = None,
        undated: bool = False,
        duration: float | None = None,
    ) -> int:
        """Sem `taken_at`, cada foto fica um dia depois da anterior e forma um grupo sozinha. Com
        `duration`, o arquivo é um vídeo sintético dessa duração, e a linha a leva."""
        self._counter += 1
        if taken_at is None and not undated:
            taken_at = datetime(2024, 1, 1, 10, 0) + timedelta(days=self._counter)
        if content_hash == "":
            content_hash = f"hash-{self._counter}"
        path = self.folder / name
        if duration is None:
            path.write_bytes(image_bytes((80, 60)))
        else:
            make_video(path, seconds=duration, size="160x120")
        with database.session() as session:
            item = InventoryItem(
                path=str(path),
                size=1,
                mtime_ns=1,
                kind=kind,
                duration_seconds=duration,
                content_hash=content_hash,
                taken_at=taken_at,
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


def reply(
    group_tag: str,
    description: str = "Um grupo.",
    *,
    outliers: Sequence[tuple[int, str]] = (),
    new_tag: tuple[str, str] | None = None,
    **protocol: Any,
) -> httpx.Response:
    content = group_answer(group_tag, description, outliers=outliers, new_tag=new_tag, **protocol)
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def database_of(client: TestClient) -> StateDatabase:
    return client.app.state.database  # type: ignore[attr-defined]


def wait_for_job(client: TestClient) -> None:
    client.app.state.jobs.wait(10)  # type: ignore[attr-defined]


def start(client: TestClient, **body: object) -> httpx.Response:
    return client.post(RUN, json=body, headers=ORIGIN)


class Stored(NamedTuple):
    group: ClassificationGroup
    member: GroupMember


def results(client: TestClient) -> dict[str, Stored]:
    """Os grupos respondidos, pelo nome do arquivo de cada mídia."""
    with database_of(client).session() as session:
        rows = (
            session.query(ClassificationGroup, GroupMember, InventoryItem.path)
            .join(GroupMember, GroupMember.group_id == ClassificationGroup.id)
            .join(InventoryItem, InventoryItem.id == GroupMember.item_id)
            .filter(ClassificationGroup.answered_at.is_not(None))
        )
        return {Path(path).name: Stored(group, member) for group, member, path in rows}


def last_job(client: TestClient) -> Job:
    with database_of(client).session() as session:
        job = session.query(Job).order_by(Job.id.desc()).first()
        assert job is not None
        return job


# --- a fila ---------------------------------------------------------------------------------


def test_the_queue_has_photos_and_readable_videos_and_skips_the_rest(
    make_client, inbox: Inbox
) -> None:
    client = make_client()
    database = database_of(client)
    plain = inbox.add(database, "comum.jpg")
    marked = inbox.add(database, "marcada.jpg")
    inbox.add(database, "nao_abre.jpg", failure_reason="Não abriu.", content_hash=None)
    inbox.add(database, "sem_hash.jpg", content_hash=None)
    video = inbox.add(database, "filme.mp4", kind="video")
    inbox.add(database, "filme_ilegivel.mp4", kind="video", failure_reason="Sem quadro.")
    inbox.add(database, "sumiu.jpg", missing=True)
    kept = inbox.add(database, "mantida.jpg")
    with database.session() as session:
        add_duplicate_mark(
            session,
            item_id=marked,
            original_path="x",
            original_location="library",
            kind="exact",
            distance=0,
        )
        session.add(KeptDuplicate(item_id=kept, content_hash="hash-7"))
        session.commit()

        plan = plan_classification(session, by_image=False)

    assert len(plan.queue) == 3
    with database.session() as session:
        queued = session.query(GroupMember.item_id).filter(
            GroupMember.group_id.in_([group.id for group in plan.queue])
        )
        assert sorted(item_id for (item_id,) in queued) == sorted([plain, kept, video])
    assert (plan.total, plan.done) == (3, 0)


def test_a_photo_whose_content_changes_returns_to_the_queue(make_client, inbox: Inbox) -> None:
    client = make_client(lambda request: reply(NATAL))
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
    assert stored.member.content_hash == "outro-conteudo"
    assert client.get(SUMMARY).json()["waiting"] == 0
    # O grupo foi refeito, não duplicado.
    assert len(results(client)) == 1


# --- o vídeo no grupo -----------------------------------------------------------------------


def mosaic_sent(request: httpx.Request) -> Image.Image:
    url = json.loads(request.content)["messages"][0]["content"][1]["image_url"]["url"]
    return Image.open(BytesIO(base64.b64decode(url.split(",", 1)[1])))


def cells_of(mosaic: Image.Image, columns: int, rows: int) -> list[Image.Image]:
    side = mosaic.width // columns
    return [
        mosaic.crop((column * side, row * side, (column + 1) * side, (row + 1) * side))
        for row in range(rows)
        for column in range(columns)
    ]


def test_a_video_joins_the_group_of_photos_by_its_middle_frame(make_client, inbox: Inbox) -> None:
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return reply(NATAL)

    client = make_client(handler)
    database = database_of(client)
    moment = datetime(2024, 6, 1, 10)
    inbox.add(database, "a.jpg", taken_at=moment)
    video = inbox.add(
        database, "filme.mp4", kind="video", taken_at=moment + timedelta(hours=1), duration=2
    )

    start(client)
    wait_for_job(client)

    assert len(sent) == 1
    text = json.loads(sent[0].content)["messages"][0]["content"][0]["text"]
    assert "mosaico de 2 mídias do mesmo grupo" in text
    mosaic = mosaic_sent(sent[0])
    # Duas células lado a lado; a do vídeo traz o quadro, não o fundo cinza.
    assert mosaic.size[0] == 2 * mosaic.size[1]
    video_cell = cells_of(mosaic, 2, 1)[1]
    assert len(video_cell.convert("RGB").getcolors(10**6) or []) > 10
    stored = results(client)
    assert {name: row.group.outcome for name, row in stored.items()} == {
        "a.jpg": "tag",
        "filme.mp4": "tag",
    }
    assert stored["filme.mp4"].member.item_id == video


def test_a_video_alone_goes_in_a_three_by_two_mosaic_of_six_frames_with_no_content_tag(
    make_client, inbox: Inbox
) -> None:
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return reply(NATAL, outliers=[(2, "Lugar/Praia")])

    client = make_client(handler)
    inbox.add(database_of(client), "filme.mp4", kind="video", duration=6)

    start(client)
    wait_for_job(client)

    assert len(sent) == 1
    text = json.loads(sent[0].content)["messages"][0]["content"][0]["text"]
    assert "6 quadros de UM vídeo" in text
    mosaic = mosaic_sent(sent[0])
    cells = cells_of(mosaic, 3, 2)
    assert mosaic.size == (3 * mosaic.size[1] // 2, mosaic.size[1])
    # Os seis quadros saem de instantes diferentes do vídeo.
    assert len({cell.convert("RGB").tobytes() for cell in cells}) == 6
    stored = results(client)["filme.mp4"]
    assert (stored.group.outcome, stored.member.content_tag) == ("tag", None)
    assert stored.member.suggested_tags == [NATAL]


# --- o modelo do lote -----------------------------------------------------------------------


def test_the_batch_resolves_the_loaded_model_once_and_stores_its_name(
    make_client, inbox: Inbox
) -> None:
    inbox.save_config(model="")
    requests: list[httpx.Request] = []
    handler = fake_model_server(
        lm_studio=[lm_studio_model("carregado", "loaded")],
        chat=lambda request: reply(NATAL),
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
    assert {stored.group.model for stored in results(client).values()} == {"carregado"}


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
        chat=lambda request: reply(NATAL),
        requests=requests,
    )
    client = make_client(handler)
    inbox.add(database_of(client), "a.jpg")

    start(client)
    wait_for_job(client)

    assert not any(request.url.path == "/api/v0/models" for request in requests)
    assert {stored.group.model for stored in results(client).values()} == {"fixado"}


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
        return reply(NATAL, "Uma árvore.")

    client = make_client(handler)
    holder["client"] = client
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        inbox.add(database_of(client), name)

    response = start(client)
    wait_for_job(client)

    assert response.status_code == 200
    assert stored_at_each_call == [0, 1, 2]
    stored = results(client)["a.jpg"]
    assert (stored.group.outcome, stored.group.tag, stored.group.description) == (
        "tag",
        NATAL,
        "Uma árvore.",
    )
    assert stored.member.suggested_tags == [NATAL]
    assert stored.group.model == "um-modelo"
    assert stored.group.calls == 1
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
        return reply(NATAL)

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
    # O primeiro grupo não volta ao modelo: 1 da primeira passada e 3 da segunda.
    assert len(calls) == 4


# --- resposta inválida e nova tentativa -----------------------------------------------------


def test_an_invalid_answer_is_recorded_as_a_failure_with_the_reason_and_the_raw_text(
    make_client, inbox: Inbox
) -> None:
    answers = iter([reply("Tag/Que/Não/Existe"), reply(NATAL)])
    client = make_client(lambda request: next(answers))
    inbox.add(database_of(client), "a.jpg")
    inbox.add(database_of(client), "b.jpg")

    start(client)
    wait_for_job(client)

    stored = results(client)
    assert stored["a.jpg"].group.outcome == "failure"
    assert stored["a.jpg"].group.failure_reason
    assert "Tag/Que/Não/Existe" in (stored["a.jpg"].group.raw_text or "")
    assert stored["a.jpg"].member.suggested_tags == []
    assert stored["b.jpg"].group.outcome == "tag"
    summary = client.get(SUMMARY).json()
    assert (summary["failed"], summary["suggestion"], summary["waiting"]) == (1, 1, 0)
    failures = client.get(FAILURES).json()
    assert [f["relative_path"] for f in failures] == ["a.jpg"]
    assert failures[0]["reason"] == stored["a.jpg"].group.failure_reason


def test_a_failure_counts_as_answered_and_only_retrying_failures_sends_it_back(
    make_client, inbox: Inbox
) -> None:
    answers = iter([reply("Tag/Que/Não/Existe"), reply(NATAL)])
    client = make_client(lambda request: next(answers))
    inbox.add(database_of(client), "a.jpg")

    start(client)
    wait_for_job(client)
    assert client.get(SUMMARY).json()["waiting"] == 0
    assert start(client).json()["status"] == "done"
    assert results(client)["a.jpg"].group.outcome == "failure"

    response = start(client, retry_failures=True)
    wait_for_job(client)

    assert response.status_code == 200
    assert results(client)["a.jpg"].group.outcome == "tag"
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
        return reply(NATAL)

    client = make_client(handler)
    for number in range(3):
        inbox.add(database_of(client), f"foto{number}.jpg")

    start(client)
    wait_for_job(client)

    job = last_job(client)
    assert (job.status, job.done, job.total) == ("stopped", 0, 3)
    assert job.stop_reason == (
        "O servidor do modelo não respondeu: Não foi possível conectar ao servidor do modelo. "
        "O grupo em curso continua na fila."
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
    assert {row.group.outcome for row in stored.values()} == {"failure"}
    assert {row.group.failure_reason for row in stored.values()} == {"erro HTTP 500"}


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
            reply(NATAL),
            httpx.Response(500, text="x"),
            httpx.Response(500, text="x"),
            reply(NATAL),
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
    client = make_client(lambda request: reply(NATAL))
    item_id = inbox.add(database_of(client), "a.jpg")
    with database_of(client).session() as session:
        item = session.get(InventoryItem, item_id)
        assert item is not None
        Path(item.path).write_bytes(b"nao e imagem")

    start(client)
    wait_for_job(client)

    stored = results(client)["a.jpg"]
    assert stored.group.outcome == "failure"
    assert stored.group.failure_reason == NO_THUMBNAIL_REASON


def test_none_of_these_is_its_own_status_with_no_tags(make_client, inbox: Inbox) -> None:
    client = make_client(lambda request: reply(NONE_OF_THESE, "Uma parede."))
    inbox.add(database_of(client), "a.jpg")

    start(client)
    wait_for_job(client)

    stored = results(client)["a.jpg"]
    assert (stored.group.outcome, stored.member.suggested_tags, stored.group.description) == (
        "none_of_these",
        [],
        "Uma parede.",
    )
    assert client.get(SUMMARY).json()["none_of_these"] == 1


# --- limites --------------------------------------------------------------------------------


def test_the_media_limit_stops_the_job_as_stopped_with_the_reason(
    make_client, inbox: Inbox
) -> None:
    client = make_client(lambda request: reply(NATAL))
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
    client = make_client(lambda request: reply(NATAL))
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
        return reply(NATAL)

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
        return reply(NATAL)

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
    client = make_client(lambda request: reply(NATAL))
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
    client = make_client(lambda request: reply(NATAL))
    inbox.add(database_of(client), "a.jpg")

    assert start(client, **body).status_code == 422


# --- recusas --------------------------------------------------------------------------------


def test_without_the_digikam_database_the_run_is_refused_with_the_reason(
    make_client, inbox: Inbox
) -> None:
    inbox.save_config(digikam=False)
    client = make_client(lambda request: reply(NATAL))
    inbox.add(database_of(client), "a.jpg")

    response = start(client)

    assert response.status_code == 400
    assert response.json()["detail"] == "Escolha o banco do digiKam na Configuração."
    assert results(client) == {}


def test_a_run_with_nothing_waiting_ends_done_with_the_reason(make_client, inbox: Inbox) -> None:
    client = make_client(lambda request: reply(NATAL))

    response = start(client)

    job = response.json()
    assert response.status_code == 200
    assert (job["status"], job["stop_reason"]) == (
        "done",
        "Nenhum grupo espera resposta.",
    )
    assert client.get("/api/jobs").json()["recent"][0]["stop_reason"] == job["stop_reason"]


def test_a_run_while_another_job_runs_waits_in_the_queue_and_starts_by_itself(
    make_client, inbox: Inbox
) -> None:
    client = make_client(lambda request: reply(NATAL))
    inbox.add(database_of(client), "a.jpg")
    release = threading.Event()
    jobs: JobRunner = client.app.state.jobs  # type: ignore[attr-defined]
    start_job(jobs, "inventory", None, done=0, total=1, work=blocked_until(release))

    queued = start(client).json()

    assert (queued["status"], queued["id"], queued["total"]) == ("queued", None, None)
    assert results(client) == {}
    # O que o trabalho da frente registrou depois do pedido entra na fila de grupos do lote.
    inbox.add(database_of(client), "b.jpg")
    release.set()
    wait_for_job(client)
    assert set(results(client)) == {"a.jpg", "b.jpg"}
    assert client.get("/api/jobs").json()["queued"] == []


# --- resumo ---------------------------------------------------------------------------------


def test_the_summary_counts_each_answer_and_warns_about_marked_duplicates(
    make_client, inbox: Inbox
) -> None:
    client = make_client(lambda request: reply(NATAL))
    database = database_of(client)
    for name in ("a.jpg", "b.jpg"):
        inbox.add(database, name)
    marked = inbox.add(database, "marcada.jpg")
    with database.session() as session:
        add_duplicate_mark(
            session,
            item_id=marked,
            original_path="x",
            original_location="library",
            kind="exact",
            distance=0,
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


# --- o grupo pelo tempo ---------------------------------------------------------------------

PRAIA = "Lugar/Praia"
DAY = datetime(2024, 6, 1, 10, 0)


def sent_text(request: httpx.Request) -> str:
    return json.loads(request.content)["messages"][0]["content"][0]["text"]


def test_a_group_is_one_call_and_each_member_gets_the_group_tag_and_its_content_tag(
    make_client, inbox: Inbox
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return reply(NATAL, "Uma ceia.", outliers=[(2, PRAIA)])

    client = make_client(handler)
    database = database_of(client)
    for number in range(3):
        inbox.add(database, f"foto{number}.jpg", taken_at=DAY + timedelta(minutes=10 * number))

    start(client)
    wait_for_job(client)

    assert len(requests) == 1
    assert "mosaico de 3 mídias" in sent_text(requests[0])
    stored = results(client)
    assert {s.group.id for s in stored.values()} == {stored["foto0.jpg"].group.id}
    assert stored["foto0.jpg"].group.calls == 1
    assert stored["foto0.jpg"].member.suggested_tags == [NATAL]
    assert stored["foto1.jpg"].member.content_tag == PRAIA
    assert stored["foto1.jpg"].member.suggested_tags == [NATAL, PRAIA]
    assert stored["foto2.jpg"].member.content_tag is None
    summary = client.get(SUMMARY).json()
    assert (summary["eligible"], summary["suggestion"], summary["waiting"]) == (3, 3, 0)
    assert (summary["groups"], summary["groups_waiting"]) == (1, 0)


def test_a_group_with_a_new_tag_stores_the_branch_and_the_name(make_client, inbox: Inbox) -> None:
    client = make_client(lambda request: reply("novo", new_tag=("Evento", "Aniversário")))
    inbox.add(database_of(client), "a.jpg")

    start(client)
    wait_for_job(client)

    group = results(client)["a.jpg"].group
    assert (group.outcome, group.new_branch, group.new_name, group.tag) == (
        "new",
        "Evento",
        "Aniversário",
        None,
    )
    assert client.get(SUMMARY).json()["new_tag"] == 1


def test_a_group_stores_the_ideal_tag_the_model_gave(make_client, inbox: Inbox) -> None:
    client = make_client(lambda request: reply(NATAL, ideal_tag="  conteudo /  Memes "))
    inbox.add(database_of(client), "a.jpg")

    start(client)
    wait_for_job(client)

    group = results(client)["a.jpg"].group
    assert (group.outcome, group.tag, group.ideal_tag) == ("tag", NATAL, "conteudo/Memes")


def test_a_group_with_more_media_than_the_mosaic_holds_splits_it_evenly_and_the_tag_is_voted(
    make_client, inbox: Inbox
) -> None:
    requests: list[httpx.Request] = []
    answers = iter([reply(NATAL), reply(PRAIA), reply(NATAL)])

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return next(answers)

    client = make_client(handler)
    for number in range(10):
        inbox.add(
            database_of(client), f"foto{number}.jpg", taken_at=DAY + timedelta(minutes=number)
        )

    start(client)
    wait_for_job(client)

    # Dez mídias com mosaico de nove: duas chamadas de cinco, sem sobra de uma.
    assert len(requests) == 2
    assert all("mosaico de 5 mídias" in sent_text(request) for request in requests)
    stored = results(client)
    assert len(stored) == 10
    # Empate de um voto cada: vale a primeira chamada.
    assert {s.group.tag for s in stored.values()} == {NATAL}
    assert stored["foto0.jpg"].group.calls == 2


def test_groups_are_formed_by_the_gap_and_the_undated_media_stays_alone(
    make_client, inbox: Inbox
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return reply(NATAL)

    client = make_client(handler)
    database = database_of(client)
    inbox.add(database, "a.jpg", taken_at=DAY)
    inbox.add(database, "b.jpg", taken_at=DAY + timedelta(hours=3))
    inbox.add(database, "c.jpg", taken_at=DAY + timedelta(hours=6, minutes=1))
    inbox.add(database, "d.jpg", undated=True)
    inbox.add(database, "e.jpg", undated=True)

    start(client)
    wait_for_job(client)

    stored = results(client)
    assert stored["a.jpg"].group.id == stored["b.jpg"].group.id
    assert len({stored[name].group.id for name in stored}) == 4
    assert len(requests) == 4


def test_an_answered_group_is_not_redone_when_another_one_changes(
    make_client, inbox: Inbox
) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(sent_text(request))
        return reply(NATAL)

    client = make_client(handler)
    database = database_of(client)
    inbox.add(database, "a.jpg", taken_at=DAY)
    inbox.add(database, "b.jpg", taken_at=DAY + timedelta(days=1))
    start(client)
    wait_for_job(client)
    first_group = results(client)["a.jpg"].group.id

    inbox.add(database, "c.jpg", taken_at=DAY + timedelta(days=1, minutes=30))
    start(client)
    wait_for_job(client)

    # O grupo de a.jpg ficou como estava; o de b.jpg ganhou um membro e foi perguntado de novo.
    assert len(calls) == 3
    stored = results(client)
    assert stored["a.jpg"].group.id == first_group
    assert stored["b.jpg"].group.id == stored["c.jpg"].group.id


def test_the_job_counts_media_and_stops_between_groups_then_resumes_from_there(
    make_client, inbox: Inbox
) -> None:
    holder: dict[str, TestClient] = {}
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append("call")
        if len(calls) == 1:
            holder["client"].post("/api/jobs/stop", headers=ORIGIN)
        return reply(NATAL)

    client = make_client(handler)
    holder["client"] = client
    database = database_of(client)
    for number in range(2):
        inbox.add(database, f"a{number}.jpg", taken_at=DAY + timedelta(minutes=number))
    for number in range(3):
        inbox.add(database, f"b{number}.jpg", taken_at=DAY + timedelta(days=1, minutes=number))

    start(client)
    wait_for_job(client)

    job = last_job(client)
    assert (job.status, job.done, job.total) == ("stopped", 2, 5)
    assert set(results(client)) == {"a0.jpg", "a1.jpg"}

    start(client)
    wait_for_job(client)

    job = last_job(client)
    assert (job.status, job.done, job.total) == ("done", 5, 5)
    assert len(calls) == 2


def test_the_media_limit_counts_media_and_ends_after_the_group_that_reaches_it(
    make_client, inbox: Inbox
) -> None:
    client = make_client(lambda request: reply(NATAL))
    database = database_of(client)
    for number in range(3):
        inbox.add(database, f"a{number}.jpg", taken_at=DAY + timedelta(minutes=number))
    inbox.add(database, "b.jpg", taken_at=DAY + timedelta(days=1))

    start(client, max_items=2)
    wait_for_job(client)

    job = last_job(client)
    assert (job.status, job.done, job.total) == ("stopped", 3, 4)
    assert job.stop_reason == "Chegou no limite de 2 mídias."


def test_the_request_carries_the_calendar_of_the_other_years_near_the_group_day(
    make_client, inbox: Inbox
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return reply(NATAL)

    client = make_client(handler)
    config = load_config()
    config.classification = ClassificationConfig(events_branch="Evento")
    save_config(config)
    # Evento/Natal na Biblioteca em 2022 e 2023, perto de 1 de junho; Lugar/Praia fora da janela.
    inbox.add_to_library(2, "2022-05-30T10:00:00.000")
    inbox.add_to_library(2, "2023-06-05T10:00:00.000")
    inbox.add_to_library(4, "2023-09-05T10:00:00.000")
    inbox.add(database_of(client), "a.jpg", taken_at=DAY)

    start(client)
    wait_for_job(client)

    text = sent_text(requests[0])
    assert "- Evento/Natal: perto desta data em 2022 e 2023" in text
    group = results(client)["a.jpg"].group
    assert group.candidates is not None
    (candidate,) = [c for c in group.candidates if c["tag"] == NATAL]
    assert cast(list[str], candidate["reasons"])[0] == "perto desta data em 2022 e 2023"


def test_the_events_branch_in_the_config_survives_a_run(make_client, inbox: Inbox) -> None:
    config = load_config()
    config.classification = ClassificationConfig(events_branch="Evento")
    save_config(config)
    client = make_client(lambda request: reply(NATAL))
    inbox.add(database_of(client), "a.jpg")

    start(client, max_items=5)
    wait_for_job(client)

    assert load_config().classification == ClassificationConfig(max_items=5, events_branch="Evento")


def test_the_events_branch_route_deduces_the_branch_with_the_most_media_per_day(
    make_client, inbox: Inbox
) -> None:
    client = make_client(lambda request: reply(NATAL))
    # Evento: duas tags em uso, concentradas em um dia cada (3 e 2 mídias por dia, média 2,5).
    # Lugar tem uma tag em uso só, espalhada em dias diferentes: não é candidato.
    for _ in range(3):
        inbox.add_to_library(2, "2022-12-24T10:00:00.000")
    for _ in range(2):
        inbox.add_to_library(5, "2023-03-10T10:00:00.000")
    inbox.add_to_library(4, "2022-05-30T10:00:00.000")
    inbox.add_to_library(4, "2022-06-30T10:00:00.000")

    body = client.get("/api/classification/events-branch").json()

    assert (body["confirmed"], body["deduced"], body["effective"]) == (None, "Evento", "Evento")
    assert body["candidates"] == [{"branch": "Evento", "tags": 2, "media": 5, "media_per_day": 2.5}]

    config = load_config()
    config.classification = ClassificationConfig(events_branch="Lugar")
    save_config(config)

    body = client.get("/api/classification/events-branch").json()
    assert (body["confirmed"], body["deduced"], body["effective"]) == ("Lugar", "Evento", "Lugar")


# --- as fotos parecidas ---------------------------------------------------------------------


def library_photos(inbox: Inbox, count: int, *, beach: int = 0) -> None:
    """`count` fotos de Natal e `beach` de Praia na Biblioteca, com arquivo, longe do dia da
    entrada."""
    library = inbox.folder.parent / "Biblioteca"
    library.mkdir(exist_ok=True)
    for tag_id, amount in ((2, count), (4, beach)):
        for _ in range(amount):
            inbox.add_to_library(tag_id, "2022-12-24T10:00:00.000")
            (library / f"b{inbox._library_images}.jpg").write_bytes(image_bytes((80, 60)))


def test_the_group_goes_to_the_model_with_the_candidates_of_the_similar_photos(
    make_client, inbox: Inbox
) -> None:
    # O voto (2 de 3) não chega ao corte do nível 0: o grupo vai ao modelo com os candidatos.
    library_photos(inbox, 2, beach=1)
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return reply(NATAL)

    embedder = FakeEmbedder()
    client = make_client(handler, embedder_loader=FakeEmbedderLoader(embedder))
    inbox.add(database_of(client), "a.jpg", taken_at=DAY)

    start(client)
    wait_for_job(client)

    assert "- Evento/Natal: 2 de 3 fotos parecidas têm esta tag" in sent_text(requests[0])
    group = results(client)["a.jpg"].group
    assert group.candidates is not None
    assert group.candidates[0]["tag"] == NATAL
    assert group.attention is None
    assert last_job(client).notice is None
    # As 3 fotos da Biblioteca entram no índice e a mídia do grupo é calculada uma vez só, na fase
    # dos vetores: a consulta usa o vetor gravado.
    assert len(embedder.embedded) == 4


def test_the_answer_that_contradicts_the_similar_photos_asks_for_attention(
    make_client, inbox: Inbox
) -> None:
    library_photos(inbox, 2, beach=1)
    client = make_client(lambda request: reply(PRAIA), embedder_loader=FakeEmbedderLoader())
    inbox.add(database_of(client), "a.jpg", taken_at=DAY)

    start(client)
    wait_for_job(client)

    group = results(client)["a.jpg"].group
    assert group.tag == PRAIA
    assert group.attention == "As fotos parecidas apontam para Evento/Natal (67% do voto)"


def test_without_the_embedding_model_the_job_goes_on_and_keeps_the_reason(
    make_client, inbox: Inbox
) -> None:
    library_photos(inbox, 3)
    client = make_client(lambda request: reply(NATAL))
    inbox.add(database_of(client), "a.jpg", taken_at=DAY)

    start(client)
    wait_for_job(client)

    job = last_job(client)
    assert job.status == "done"
    assert job.notice == (
        "Fotos parecidas indisponíveis: modelo indisponível no teste. "
        "O trabalho seguiu sem esse sinal."
    )
    group = results(client)["a.jpg"].group
    assert group.tag == NATAL and not group.candidates


def test_with_the_similar_photos_off_the_embedding_model_is_not_loaded(
    make_client, inbox: Inbox
) -> None:
    library_photos(inbox, 3)
    config = load_config()
    config.classification = ClassificationConfig(similar_photos=False)
    save_config(config)
    embedder = FakeEmbedder()
    client = make_client(lambda request: reply(NATAL), embedder_loader=FakeEmbedderLoader(embedder))
    inbox.add(database_of(client), "a.jpg", taken_at=DAY)

    start(client)
    wait_for_job(client)

    assert embedder.embedded == []
    assert last_job(client).notice is None
    assert not results(client)["a.jpg"].group.candidates


# --- os grupos pela imagem e pelo tempo -----------------------------------------------------

RED, BLUE = (220, 20, 20), (20, 20, 220)


def paint(inbox: Inbox, name: str, color: tuple[int, int, int]) -> None:
    """Troca o arquivo da mídia por uma imagem de cor única: o FakeEmbedder dá a mesma cena às de
    mesma cor e cenas distantes às de cores diferentes."""
    buffer = BytesIO()
    Image.new("RGB", (80, 60), color).save(buffer, format="JPEG")
    (inbox.folder / name).write_bytes(buffer.getvalue())


def add_painted(
    inbox: Inbox, database: StateDatabase, name: str, color: tuple[int, int, int], **options: Any
) -> int:
    item_id = inbox.add(database, name, **options)
    paint(inbox, name, color)
    return item_id


def groups_of(client: TestClient) -> list[set[str]]:
    """Os nomes das mídias de cada grupo do estado, do mais antigo ao mais novo."""
    with database_of(client).session() as session:
        rows = session.execute(
            select(GroupMember.group_id, InventoryItem.path)
            .join(InventoryItem, InventoryItem.id == GroupMember.item_id)
            .order_by(GroupMember.group_id, GroupMember.id)
        )
        by_group: dict[int, set[str]] = {}
        for group_id, path in rows:
            by_group.setdefault(group_id, set()).add(Path(path).name)
        return list(by_group.values())


def vector_count(client: TestClient) -> int:
    with database_of(client).session() as session:
        return session.query(ItemVector).count()


def test_a_time_group_with_two_scenes_is_split_by_the_image(make_client, inbox: Inbox) -> None:
    library_photos(inbox, 3)
    client = make_client(lambda request: reply(NATAL), embedder_loader=FakeEmbedderLoader())
    database = database_of(client)
    for number, color in enumerate([RED, BLUE, RED, BLUE]):
        add_painted(
            inbox,
            database,
            f"foto{number}.jpg",
            color,
            taken_at=DAY + timedelta(minutes=number),
        )

    start(client)
    wait_for_job(client)

    assert sorted(map(sorted, groups_of(client))) == [
        ["foto0.jpg", "foto2.jpg"],
        ["foto1.jpg", "foto3.jpg"],
    ]
    assert vector_count(client) == 4


def test_without_vectors_the_groups_are_by_time_only(make_client, inbox: Inbox) -> None:
    client = make_client(lambda request: reply(NATAL))
    database = database_of(client)
    for number, color in enumerate([RED, BLUE]):
        add_painted(
            inbox, database, f"foto{number}.jpg", color, taken_at=DAY + timedelta(minutes=number)
        )

    start(client)
    wait_for_job(client)

    assert groups_of(client) == [{"foto0.jpg", "foto1.jpg"}]
    assert vector_count(client) == 0


def test_with_the_similar_photos_off_the_groups_are_by_time_only(make_client, inbox: Inbox) -> None:
    library_photos(inbox, 3)
    config = load_config()
    config.classification = ClassificationConfig(similar_photos=False)
    save_config(config)
    client = make_client(lambda request: reply(NATAL), embedder_loader=FakeEmbedderLoader())
    database = database_of(client)
    for number, color in enumerate([RED, BLUE]):
        add_painted(
            inbox, database, f"foto{number}.jpg", color, taken_at=DAY + timedelta(minutes=number)
        )

    start(client)
    wait_for_job(client)

    assert groups_of(client) == [{"foto0.jpg", "foto1.jpg"}]
    assert vector_count(client) == 0


def test_downloaded_media_from_different_days_joins_by_the_image(make_client, inbox: Inbox) -> None:
    library_photos(inbox, 3)
    client = make_client(lambda request: reply(NATAL), embedder_loader=FakeEmbedderLoader())
    database = database_of(client)
    add_painted(inbox, database, "Screenshot_1.jpg", RED, taken_at=DAY)
    add_painted(inbox, database, "Screenshot_2.jpg", RED, taken_at=DAY + timedelta(days=30))
    # A foto sem dado de câmera também é mídia baixada; a com dado de câmera segue o tempo.
    downloaded = add_painted(inbox, database, "baixada.jpg", RED, taken_at=DAY + timedelta(days=60))
    camera = add_painted(inbox, database, "camera.jpg", RED, taken_at=DAY + timedelta(days=90))
    undated = add_painted(inbox, database, "sem_data.jpg", RED, undated=True)
    with database.session() as session:
        session.execute(
            update(InventoryItem)
            .where(InventoryItem.id == downloaded)
            .values(has_camera_data=False)
        )
        session.execute(
            update(InventoryItem).where(InventoryItem.id == camera).values(has_camera_data=True)
        )
        session.commit()
    assert undated

    start(client)
    wait_for_job(client)

    assert sorted(map(sorted, groups_of(client))) == [
        ["Screenshot_1.jpg", "Screenshot_2.jpg", "baixada.jpg", "sem_data.jpg"],
        ["camera.jpg"],
    ]


def test_downloaded_media_without_a_vector_stays_in_its_time_group(
    make_client, inbox: Inbox
) -> None:
    # Com as fotos parecidas ligadas e nenhum vetor, os grupos são os de só pelo tempo.
    client = make_client(lambda request: reply(NATAL))
    database = database_of(client)
    next_day = DAY + timedelta(days=1)
    add_painted(inbox, database, "camera_1.jpg", RED, taken_at=DAY)
    add_painted(inbox, database, "Screenshot_1.jpg", RED, taken_at=DAY + timedelta(minutes=10))
    add_painted(inbox, database, "Screenshot_2.jpg", RED, taken_at=next_day)
    add_painted(inbox, database, "camera_2.jpg", RED, taken_at=next_day + timedelta(minutes=5))

    start(client)
    wait_for_job(client)

    assert groups_of(client) == [
        {"camera_1.jpg", "Screenshot_1.jpg"},
        {"Screenshot_2.jpg", "camera_2.jpg"},
    ]
    with database.session() as session:
        by_time = [
            [entry.item_id for entry in group.entries]
            for group in time_groups(session, by_image=False)
        ]
        by_image = [
            [entry.item_id for entry in group.entries]
            for group in time_groups(session, by_image=True)
        ]
    assert by_image == by_time


def test_the_vector_phase_computes_only_the_missing_ones_and_the_groups_come_after_it(
    make_client, inbox: Inbox
) -> None:
    library_photos(inbox, 2, beach=1)
    embedder = FakeEmbedder()
    answered_during_vectors: list[int] = []
    client_box: list[TestClient] = []

    def handler(request: httpx.Request) -> httpx.Response:
        # Toda resposta chega com os vetores das 4 mídias já gravados.
        answered_during_vectors.append(vector_count(client_box[0]))
        return reply(NATAL)

    client = make_client(handler, embedder_loader=FakeEmbedderLoader(embedder))
    client_box.append(client)
    database = database_of(client)
    for number, color in enumerate([RED, BLUE, RED, BLUE]):
        add_painted(
            inbox, database, f"foto{number}.jpg", color, taken_at=DAY + timedelta(minutes=number)
        )
    # Um vetor de outro modelo conta como ausente; o da foto 0 é válido e não se recalcula.
    start(client)
    wait_for_job(client)
    assert set(answered_during_vectors) == {4}
    with database.session() as session:
        item = session.query(InventoryItem).filter(InventoryItem.path.like("%foto1.jpg")).one()
        stored = session.query(ItemVector).filter(ItemVector.item_id == item.id).one()
        stored.model = "outro-modelo"
        session.commit()
    embedder.embedded.clear()

    start(client)
    wait_for_job(client)

    assert [Path(str(source)).name for source in embedder.embedded] == ["foto1.jpg"]
    assert vector_count(client) == 4


def test_a_video_has_the_mean_vector_of_its_frames(make_client, inbox: Inbox) -> None:
    library_photos(inbox, 3)
    embedder = FakeEmbedder()
    client = make_client(lambda request: reply(NATAL), embedder_loader=FakeEmbedderLoader(embedder))
    database = database_of(client)
    video = inbox.add(database, "filme.mp4", kind="video", taken_at=DAY, duration=2)

    start(client)
    wait_for_job(client)

    # Os 3 primeiros quadros que chegam ao embedder são os da fase dos vetores.
    frames = [source for source in embedder.embedded if isinstance(source, bytes)][:3]
    assert len(frames) == 3
    mean = np.mean([FakeEmbedder().embed(frame) for frame in frames], axis=0)
    with database.session() as session:
        stored = session.query(ItemVector).filter(ItemVector.item_id == video).one()
        vector = np.frombuffer(stored.vector, dtype=np.float32)
    assert vector == pytest.approx(mean / np.linalg.norm(mean), abs=1e-5)
