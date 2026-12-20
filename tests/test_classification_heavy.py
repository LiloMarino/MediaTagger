"""O nível 2 da cascata: o modelo maior responde de novo os grupos que o modelo de visão deixou sem
resolução."""

import json
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from backend.classification.models import ClassificationGroup, GroupMember
from backend.config import load_config, save_config
from backend.jobs import Job
from backend.llm import NONE_OF_THESE
from backend.review.service import ReviewTarget, decide, group_key
from helpers import ORIGIN
from test_classification_batch import (
    NATAL,
    PRAIA,
    RUN,
    SUMMARY,
    Inbox,
    database_of,
    last_job,
    reply,
    results,
    start,
    wait_for_job,
)

HEAVY = "modelo-grande"
HEAVY_TIMEOUT = 99
LEAVE_UNTAGGED = "/api/review/leave-untagged"


@pytest.fixture
def inbox(app_dirs: Path) -> Inbox:
    inbox = Inbox(app_dirs)
    inbox.save_config()
    return inbox


def with_heavy_model(heavy: str = HEAVY) -> None:
    config = load_config()
    config.classification = config.classification.model_copy(
        update={"heavy_model": heavy, "heavy_timeout_seconds": HEAVY_TIMEOUT}
    )
    save_config(config)


def model_of(request: httpx.Request) -> str:
    return json.loads(request.content)["model"]


class Server:
    """O servidor local de dois modelos: o de visão responde cada foto pela tag e pela confiança
    que o teste combinou para o arquivo; o maior responde `heavy_tag`."""

    def __init__(self) -> None:
        self.confidence = "low"
        self.heavy_tag = PRAIA
        self.heavy_fails = False
        # Roda uma vez, na primeira pergunta ao modelo maior, com o lote já em andamento.
        self.during_heavy: Callable[[], None] | None = None
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if model_of(request) == HEAVY:
            if self.during_heavy is not None:
                action, self.during_heavy = self.during_heavy, None
                action()
            if self.heavy_fails:
                return httpx.Response(500, text="falhou")
            return reply(self.heavy_tag, "Uma praia.", confidence="high")
        return reply(NATAL, confidence=self.confidence)

    def asked(self, model: str) -> int:
        return sum(model_of(request) == model for request in self.requests)


def level_two(client: TestClient, **body: object) -> httpx.Response:
    return start(client, mode="level_two", **body)


def answer_with_vision_model(client: TestClient, inbox: Inbox, names: list[str]) -> None:
    for name in names:
        inbox.add(database_of(client), name)
    start(client)
    wait_for_job(client)


def test_the_larger_model_answers_the_low_confidence_groups_at_level_two(
    make_client, inbox: Inbox
) -> None:
    with_heavy_model()
    server = Server()
    client = make_client(server)
    answer_with_vision_model(client, inbox, ["a.jpg", "b.jpg"])
    with database_of(client).session() as session:
        session.execute(
            update(ClassificationGroup).values(
                added_tags=[{"tag": "Conteúdo/Memes", "reason": "parecidas"}]
            )
        )
        session.commit()
    server.requests.clear()

    response = level_two(client)
    wait_for_job(client)

    assert response.status_code == 200
    assert server.asked("um-modelo") == 0
    assert server.asked(HEAVY) == 2
    stored = results(client)["a.jpg"]
    assert (stored.group.level, stored.group.model, stored.group.tag) == (2, HEAVY, PRAIA)
    assert stored.group.confidence == "high"
    assert stored.group.added_tags is None
    assert stored.member.suggested_tags == [PRAIA]
    assert last_job(client).kind == "level_two"


def test_the_larger_model_call_uses_its_own_timeout(make_client, inbox: Inbox) -> None:
    with_heavy_model()
    server = Server()
    client = make_client(server)
    answer_with_vision_model(client, inbox, ["a.jpg"])
    server.requests.clear()

    level_two(client)
    wait_for_job(client)

    [request] = server.requests
    assert request.extensions["timeout"]["read"] == HEAVY_TIMEOUT


def test_none_of_these_goes_to_the_larger_model_even_with_high_confidence(
    make_client, inbox: Inbox
) -> None:
    with_heavy_model()
    answers = {
        "um-modelo": reply(NONE_OF_THESE, confidence="high"),
        HEAVY: reply(NATAL, confidence="high"),
    }
    client = make_client(lambda request: answers[model_of(request)])
    answer_with_vision_model(client, inbox, ["a.jpg"])
    assert results(client)["a.jpg"].group.outcome == "none_of_these"

    level_two(client)
    wait_for_job(client)

    stored = results(client)["a.jpg"].group
    assert (stored.level, stored.outcome, stored.tag) == (2, "tag", NATAL)


def test_a_group_the_vision_model_resolved_stays_out(make_client, inbox: Inbox) -> None:
    with_heavy_model()
    server = Server()
    server.confidence = "high"
    client = make_client(server)
    answer_with_vision_model(client, inbox, ["a.jpg"])

    summary = client.get(SUMMARY).json()
    response = level_two(client)

    assert summary["heavy_candidate_groups"] == 0
    assert response.json()["stop_reason"] == "Nenhum grupo espera o modelo maior."
    assert server.asked(HEAVY) == 0


def test_a_group_with_a_decision_in_the_review_stays_out(make_client, inbox: Inbox) -> None:
    with_heavy_model()
    server = Server()
    client = make_client(server)
    answer_with_vision_model(client, inbox, ["a.jpg", "b.jpg"])
    decided = results(client)["a.jpg"].group.id
    approve = client.post(
        "/api/review/decide",
        json={"target": {"group": group_key(decided)}, "decision": "accept"},
        headers=ORIGIN,
    )
    assert approve.status_code == 200
    server.requests.clear()

    assert client.get(SUMMARY).json()["heavy_candidate_groups"] == 1
    level_two(client)
    wait_for_job(client)

    assert server.asked(HEAVY) == 1
    assert results(client)["a.jpg"].group.level == 1
    assert results(client)["b.jpg"].group.level == 2


def test_a_group_decided_during_the_batch_keeps_its_decision_and_its_answer(
    make_client, inbox: Inbox
) -> None:
    with_heavy_model()
    server = Server()
    client = make_client(server)
    answer_with_vision_model(client, inbox, ["a.jpg", "b.jpg"])
    later = results(client)["b.jpg"].group.id

    def decide_later_group() -> None:
        with database_of(client).session() as session:
            decide(session, ReviewTarget(group=group_key(later)), "accept")

    server.during_heavy = decide_later_group
    server.requests.clear()

    level_two(client)
    wait_for_job(client)

    assert server.asked(HEAVY) == 2
    assert results(client)["a.jpg"].group.level == 2
    kept = results(client)["b.jpg"]
    assert (kept.group.level, kept.group.model, kept.group.tag) == (1, "um-modelo", NATAL)
    assert kept.member.suggested_tags == [NATAL]
    assert "1 grupo foi decidido na Revisão durante o lote e ficou como estava." in (
        last_job(client).notice or ""
    )
    assert client.get(SUMMARY).json()["heavy_candidate_groups"] == 0


def test_a_group_of_the_similar_photos_stays_out(make_client, inbox: Inbox) -> None:
    with_heavy_model()
    server = Server()
    client = make_client(server)
    answer_with_vision_model(client, inbox, ["a.jpg"])
    with database_of(client).session() as session:
        session.execute(update(ClassificationGroup).values(level=0))
        session.commit()

    assert client.get(SUMMARY).json()["heavy_candidate_groups"] == 0


def test_the_larger_model_does_not_pick_up_a_level_two_group_again(
    make_client, inbox: Inbox
) -> None:
    with_heavy_model()
    server = Server()
    # O modelo maior também responde com confiança baixa: o grupo segue sem resolução.
    server.heavy_tag = NATAL
    client = make_client(server)
    answer_with_vision_model(client, inbox, ["a.jpg"])
    level_two(client)
    wait_for_job(client)
    server.requests.clear()

    summary = client.get(SUMMARY).json()
    second = level_two(client)

    assert summary["heavy_candidate_groups"] == 0
    assert second.json()["status"] == "done"
    assert server.asked(HEAVY) == 0


def test_a_failure_of_the_larger_model_keeps_the_level_one_answer(
    make_client, inbox: Inbox
) -> None:
    with_heavy_model()
    server = Server()
    client = make_client(server)
    answer_with_vision_model(client, inbox, ["a.jpg"])
    server.heavy_fails = True

    level_two(client)
    wait_for_job(client)

    stored = results(client)["a.jpg"]
    assert (stored.group.level, stored.group.model, stored.group.tag) == (1, "um-modelo", NATAL)
    assert stored.group.outcome == "tag"
    assert stored.member.suggested_tags == [NATAL]
    assert "O modelo maior não respondeu 1 grupo" in (last_job(client).notice or "")
    assert client.get(SUMMARY).json()["heavy_candidate_groups"] == 1


def test_without_a_larger_model_the_run_is_refused_and_the_summary_says_so(
    make_client, inbox: Inbox
) -> None:
    server = Server()
    client = make_client(server)
    answer_with_vision_model(client, inbox, ["a.jpg"])

    response = level_two(client)

    assert response.status_code == 400
    assert "modelo maior" in response.json()["detail"]
    summary = client.get(SUMMARY).json()
    assert (summary["has_heavy_model"], summary["heavy_candidate_groups"]) == (False, 1)


def test_resuming_runs_level_two_again_where_it_stopped(make_client, inbox: Inbox) -> None:
    with_heavy_model()
    server = Server()
    client = make_client(server)
    answer_with_vision_model(client, inbox, ["a.jpg", "b.jpg", "c.jpg"])
    server.requests.clear()

    level_two(client, max_items=1)
    wait_for_job(client)
    stopped = last_job(client)
    assert (stopped.kind, stopped.status) == ("level_two", "stopped")
    assert server.asked(HEAVY) == 1
    assert load_config().classification.max_items == 1

    level_two(client, max_items=None)
    wait_for_job(client)

    assert server.asked(HEAVY) == 3
    assert {stored.group.level for stored in results(client).values()} == {2}
    with database_of(client).session() as session:
        assert session.query(Job).filter(Job.kind == "level_two").count() == 2


def test_the_summary_counts_what_the_larger_model_answered(make_client, inbox: Inbox) -> None:
    with_heavy_model()
    server = Server()
    client = make_client(server)
    answer_with_vision_model(client, inbox, ["a.jpg", "b.jpg"])
    before = client.get(SUMMARY).json()
    assert (before["has_heavy_model"], before["heavy_candidate_groups"]) == (True, 2)
    assert (before["heavy_candidates"], before["heavy_answered"]) == (2, 0)

    level_two(client)
    wait_for_job(client)

    after = client.get(SUMMARY).json()
    assert (after["heavy_answered"], after["heavy_answered_groups"]) == (2, 2)
    assert after["model_answered"] == 2
    assert (after["heavy_candidate_groups"], after["suggestion"]) == (0, 2)


def test_the_larger_model_answer_replaces_the_fields_of_the_previous_one(
    make_client, inbox: Inbox
) -> None:
    with_heavy_model()
    answers = {
        "um-modelo": reply(NONE_OF_THESE, "Algo.", confidence="low", kind="existing"),
        HEAVY: reply(PRAIA, "Uma praia.", confidence="high"),
    }
    client = make_client(lambda request: answers[model_of(request)])
    answer_with_vision_model(client, inbox, ["a.jpg"])
    with database_of(client).session() as session:
        member = session.query(GroupMember).one()
        assert member.suggested_tags == []

    level_two(client)
    wait_for_job(client)

    stored = results(client)["a.jpg"]
    assert (stored.group.description, stored.group.outcome) == ("Uma praia.", "tag")
    assert stored.member.suggested_tags == [PRAIA]


def test_the_run_route_validates_the_mode(make_client, inbox: Inbox) -> None:
    client = make_client(Server())

    response = client.post(RUN, json={"mode": "level_three"}, headers=ORIGIN)

    assert response.status_code == 422
