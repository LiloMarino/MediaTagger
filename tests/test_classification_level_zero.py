from datetime import datetime
from pathlib import Path

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.classification.models import ClassificationGroup
from backend.config import ClassificationConfig, load_config, save_config
from backend.evaluation.level_zero import automatic_cutoff
from backend.evaluation.models import EvalGroup, EvalItem, EvalRun
from backend.jobs import Job
from backend.media import MediaError
from backend.similarity.level_zero import (
    FALLBACK_CUTOFF,
    CutoffResult,
    default_cutoff,
    resolved_tag,
)
from backend.state import StateDatabase, utc_now
from helpers import FakeEmbedder, FakeEmbedderLoader, image_bytes
from test_classification_batch import (
    NATAL,
    PRAIA,
    SUMMARY,
    Inbox,
    database_of,
    last_job,
    reply,
    results,
    start,
    wait_for_job,
)

DAY = datetime(2024, 6, 1, 10, 0)
LEVEL_ZERO = {"mode": "level_zero", "max_items": None, "stop_at": None, "retry_failures": False}
MODEL = {"mode": "model", "max_items": None, "stop_at": None, "retry_failures": False}
GROUPS = "/api/review/groups"
WITHOUT_VECTOR = "sem_vetor.jpg"


@pytest.fixture
def inbox(app_dirs: Path) -> Inbox:
    inbox = Inbox(app_dirs)
    inbox.save_config()
    return inbox


def library_votes(inbox: Inbox, natal: int, beach: int) -> None:
    """A Biblioteca com `natal` fotos de Evento/Natal e `beach` de Lugar/Praia, todas da mesma
    cena: a consulta de qualquer mídia da entrada vê essas fotos e mais nenhuma."""
    library = inbox.folder.parent / "Biblioteca"
    library.mkdir(exist_ok=True)
    for tag_id, count in ((2, natal), (4, beach)):
        for _ in range(count):
            inbox.add_to_library(tag_id, "2022-12-24T10:00:00.000")
            (library / f"b{inbox._library_images}.jpg").write_bytes(image_bytes((80, 60)))


class Requests:
    """As chamadas ao servidor do modelo; o nível 0 não faz nenhuma."""

    def __init__(self) -> None:
        self.sent: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.sent.append(request)
        return reply(NATAL)


class PickyEmbedder(FakeEmbedder):
    """O embedder que não consegue vetor da mídia de nome `without_vector`: o arquivo abre para o
    modelo de visão, e a mídia fica sem vetor."""

    def embed(self, source: Path | bytes) -> np.ndarray:
        if isinstance(source, Path) and source.name == WITHOUT_VECTOR:
            raise MediaError("A imagem não abre.")
        return super().embed(source)


def picky_client(make_client, handler) -> TestClient:
    return make_client(handler, embedder_loader=FakeEmbedderLoader(PickyEmbedder()))


# --- a regra do corte e da margem -----------------------------------------------------------


@pytest.mark.parametrize(
    ("ranked", "cutoff", "tag"),
    [
        ([("A", 0.8), ("B", 0.2)], 0.8, "A"),
        ([("A", 0.79), ("B", 0.21)], 0.8, None),
        ([("A", 0.6), ("B", 0.5)], 0.5, None),
        ([("A", 0.7), ("B", 0.5)], 0.5, "A"),
        ([("A", 0.6)], 0.6, "A"),
        ([], 0.5, None),
    ],
)
def test_the_leader_resolves_at_the_cutoff_and_needs_the_margin_over_the_second(
    ranked: list[tuple[str, float]], cutoff: float, tag: str | None
) -> None:
    assert resolved_tag(ranked, cutoff) == tag


def test_the_default_cutoff_is_the_lowest_with_enough_precision_and_enough_resolved() -> None:
    results = [
        CutoffResult(0.5, 100, 60, 40),
        CutoffResult(0.55, 100, 50, 47),
        CutoffResult(0.6, 100, 40, 40),
        CutoffResult(0.65, 100, 29, 29),
    ]

    assert default_cutoff(results) == 0.6
    assert default_cutoff([CutoffResult(0.5, 100, 29, 29)]) == FALLBACK_CUTOFF
    assert default_cutoff([CutoffResult(0.5, 100, 40, 37)]) == FALLBACK_CUTOFF
    assert default_cutoff([]) == FALLBACK_CUTOFF


# --- classificar sem o modelo ---------------------------------------------------------------


def test_the_group_is_resolved_at_the_exact_cutoff_without_calling_the_model(
    make_client, inbox: Inbox
) -> None:
    library_votes(inbox, 8, 2)
    requests = Requests()
    client = make_client(requests.handler, embedder_loader=FakeEmbedderLoader())
    inbox.add(database_of(client), "a.jpg", taken_at=DAY)

    start(client, **LEVEL_ZERO)
    wait_for_job(client)

    stored = results(client)["a.jpg"]
    assert (stored.group.level, stored.group.outcome, stored.group.tag) == (0, "tag", NATAL)
    assert (stored.group.kind, stored.group.confidence) == ("existing", "high")
    assert stored.group.model is None and stored.group.calls is None
    assert stored.group.candidates is not None
    leader, second = stored.group.candidates
    assert (leader["tag"], leader["share"]) == (NATAL, 0.8)
    assert leader["reasons"] == ["8 das 10 fotos mais parecidas têm Evento/Natal"]
    assert (second["tag"], second["share"]) == (PRAIA, 0.2)
    assert stored.member.suggested_tags == [NATAL]
    assert requests.sent == []
    assert last_job(client).status == "done"


def test_the_group_just_below_the_cutoff_keeps_waiting_for_the_model(
    make_client, inbox: Inbox
) -> None:
    library_votes(inbox, 7, 3)
    requests = Requests()
    client = make_client(requests.handler, embedder_loader=FakeEmbedderLoader())
    inbox.add(database_of(client), "a.jpg", taken_at=DAY)

    start(client, **LEVEL_ZERO)
    wait_for_job(client)

    assert results(client) == {}
    summary = client.get(SUMMARY).json()
    assert (summary["level_zero"], summary["waiting"], summary["groups_waiting"]) == (0, 1, 1)
    assert requests.sent == []


def test_the_votes_of_every_media_of_the_group_count_in_the_reason(
    make_client, inbox: Inbox
) -> None:
    library_votes(inbox, 9, 1)
    client = make_client(Requests().handler, embedder_loader=FakeEmbedderLoader())
    database = database_of(client)
    inbox.add(database, "a.jpg", taken_at=DAY)
    inbox.add(database, "b.jpg", taken_at=DAY)

    start(client, **LEVEL_ZERO)
    wait_for_job(client)

    group = results(client)["a.jpg"].group
    assert group.candidates is not None
    assert group.candidates[0]["reasons"] == [
        "18 de 20 fotos parecidas (as mais próximas de 2 mídias do grupo) têm Evento/Natal"
    ]


def test_a_group_without_a_vector_waits_and_the_model_stores_level_one(
    make_client, inbox: Inbox
) -> None:
    library_votes(inbox, 10, 0)
    requests = Requests()
    client = picky_client(make_client, requests.handler)
    database = database_of(client)
    inbox.add(database, "a.jpg", taken_at=DAY)
    inbox.add(database, WITHOUT_VECTOR, taken_at=datetime(2024, 7, 1, 10, 0))

    start(client, **LEVEL_ZERO)
    wait_for_job(client)
    assert set(results(client)) == {"a.jpg"}
    assert requests.sent == []

    start(client, **MODEL)
    wait_for_job(client)

    stored = results(client)
    assert (stored["a.jpg"].group.level, stored[WITHOUT_VECTOR].group.level) == (0, 1)
    # O modelo só vê o grupo que o nível 0 deixou.
    assert len(requests.sent) == 1


def test_asking_the_model_applies_the_similar_photos_first(make_client, inbox: Inbox) -> None:
    library_votes(inbox, 10, 0)
    requests = Requests()
    client = picky_client(make_client, requests.handler)
    database = database_of(client)
    inbox.add(database, "a.jpg", taken_at=DAY)
    inbox.add(database, WITHOUT_VECTOR, taken_at=datetime(2024, 7, 1, 10, 0))

    start(client, **MODEL)
    wait_for_job(client)

    stored = results(client)
    assert (stored["a.jpg"].group.level, stored[WITHOUT_VECTOR].group.level) == (0, 1)
    # Só o grupo que o voto não resolveu chega ao modelo.
    assert len(requests.sent) == 1


def test_each_batch_has_its_own_job_kind_and_the_summary_shows_the_last_of_either(
    make_client, inbox: Inbox
) -> None:
    library_votes(inbox, 10, 0)
    client = picky_client(make_client, lambda request: reply(NATAL))
    database = database_of(client)
    inbox.add(database, "a.jpg", taken_at=DAY)
    inbox.add(database, WITHOUT_VECTOR, taken_at=datetime(2024, 7, 1, 10, 0))

    start(client, **LEVEL_ZERO)
    wait_for_job(client)
    assert last_job(client).kind == "level_zero"
    assert client.get(SUMMARY).json()["last_job"]["kind"] == "level_zero"

    start(client, **MODEL)
    wait_for_job(client)
    assert last_job(client).kind == "classification"
    assert client.get(SUMMARY).json()["last_job"]["kind"] == "classification"


def test_the_model_answer_is_stored_as_level_one(make_client, inbox: Inbox) -> None:
    client = make_client(lambda request: reply(NATAL))
    inbox.add(database_of(client), "a.jpg", taken_at=DAY)

    start(client, **MODEL)
    wait_for_job(client)

    assert results(client)["a.jpg"].group.level == 1


def test_without_the_similar_photos_the_level_zero_is_refused_and_the_model_still_runs(
    make_client, inbox: Inbox
) -> None:
    config = load_config()
    config.classification = ClassificationConfig(similar_photos=False)
    save_config(config)
    client = make_client(lambda request: reply(NATAL))
    inbox.add(database_of(client), "a.jpg", taken_at=DAY)

    refused = start(client, **LEVEL_ZERO)

    assert refused.status_code == 400
    assert "Ligue as fotos parecidas" in refused.json()["detail"]
    start(client, **MODEL)
    wait_for_job(client)
    assert results(client)["a.jpg"].group.level == 1


def test_the_summary_splits_the_media_by_the_level_that_answered(make_client, inbox: Inbox) -> None:
    library_votes(inbox, 10, 0)
    client = picky_client(make_client, lambda request: reply(NATAL))
    database = database_of(client)
    inbox.add(database, "a.jpg", taken_at=DAY)
    inbox.add(database, "b.jpg", taken_at=DAY)
    inbox.add(database, WITHOUT_VECTOR, taken_at=datetime(2024, 8, 1, 10, 0))

    before = client.get(SUMMARY).json()
    assert (before["eligible"], before["waiting"], before["level_zero"]) == (3, 3, 0)

    start(client, **LEVEL_ZERO)
    wait_for_job(client)
    middle = client.get(SUMMARY).json()
    assert (middle["level_zero"], middle["level_zero_groups"]) == (2, 1)
    assert (middle["waiting"], middle["groups_waiting"]) == (1, 1)
    assert (middle["model_answered"], middle["suggestion"]) == (0, 0)

    start(client, **MODEL)
    wait_for_job(client)
    after = client.get(SUMMARY).json()
    assert (after["level_zero"], after["waiting"]) == (2, 0)
    assert (after["model_answered"], after["model_answered_groups"]) == (1, 1)
    assert after["suggestion"] == 1


def test_the_review_group_says_which_level_answered(make_client, inbox: Inbox) -> None:
    library_votes(inbox, 10, 0)
    client = make_client(lambda request: reply(NATAL), embedder_loader=FakeEmbedderLoader())
    inbox.add(database_of(client), "a.jpg", taken_at=DAY)

    start(client, **LEVEL_ZERO)
    wait_for_job(client)

    groups = client.get(GROUPS, params={"situation": "similar"}).json()["groups"]
    assert [(group["level"], group["tag"]) for group in groups] == [(0, NATAL)]
    assert groups[0]["candidates"][0]["reasons"] == [
        "10 das 10 fotos mais parecidas têm Evento/Natal"
    ]


# --- o corte automático ---------------------------------------------------------------------


def add_run(
    session: Session,
    *,
    status: str,
    confident: int,
    wrong: int,
) -> int:
    """Uma rodada com `confident` grupos de uma mídia em que as fotos parecidas dão Natal com 0,9 e
    acertam, e `wrong` em que dão Natal com 0,6 e erram (a mídia é de Praia)."""
    run = EvalRun(
        created_at=utc_now(),
        base_url="http://modelo.test/v1",
        model="um-modelo",
        max_side=64,
        tag_paths=[NATAL, PRAIA],
        branches=["Evento"],
        requested_size=confident + wrong,
        seed=1,
        mosaic_size=9,
        use_calendar=True,
        events_branch=None,
        similar_photos=True,
    )
    session.add(run)
    session.flush()
    session.add(
        Job(
            kind="evaluation",
            subject_id=run.id,
            status=status,
            done=0,
            total=0,
            phase=None,
            error=None,
            stop_reason=None,
            notice=None,
            started_at=utc_now(),
        )
    )
    for share, true_tag, count in ((0.9, NATAL, confident), (0.6, PRAIA, wrong)):
        for _ in range(count):
            group = EvalGroup(
                run_id=run.id,
                calendar=[],
                status="done",
                candidates=[
                    {"tag": NATAL, "reasons": [], "share": share},
                    {"tag": PRAIA, "reasons": [], "share": round(1 - share, 3)},
                ],
            )
            session.add(group)
            session.flush()
            session.add(
                EvalItem(group_id=group.id, digikam_image_id=1, path="a.jpg", true_tags=[true_tag])
            )
    session.commit()
    return run.id


@pytest.fixture
def state(app_dirs: Path):
    database = StateDatabase()
    database.open()
    yield database
    database.close()


def test_the_automatic_cutoff_is_the_lowest_one_with_95_percent_over_30_resolved(
    state: StateDatabase,
) -> None:
    with state.session() as session:
        add_run(session, status="done", confident=30, wrong=10)
        # A 0,50 a 0,60 a rodada resolve 40 mídias e acerta 30; a partir de 0,65 resolve as 30
        # certas.
        assert automatic_cutoff(session) == 0.65


def test_fewer_than_30_resolved_media_fall_back_to_the_default_cutoff(
    state: StateDatabase,
) -> None:
    with state.session() as session:
        add_run(session, status="done", confident=29, wrong=0)
        assert automatic_cutoff(session) == FALLBACK_CUTOFF


def test_without_a_finished_run_the_automatic_cutoff_is_the_fallback(state: StateDatabase) -> None:
    with state.session() as session:
        assert automatic_cutoff(session) == FALLBACK_CUTOFF
        add_run(session, status="stopped", confident=40, wrong=0)
        assert automatic_cutoff(session) == FALLBACK_CUTOFF


def test_the_automatic_cutoff_comes_from_the_last_finished_run(state: StateDatabase) -> None:
    with state.session() as session:
        add_run(session, status="done", confident=30, wrong=10)
        add_run(session, status="stopped", confident=40, wrong=0)
        assert automatic_cutoff(session) == 0.65


def test_the_classification_applies_the_automatic_cutoff(make_client, inbox: Inbox) -> None:
    library_votes(inbox, 7, 3)
    client = make_client(Requests().handler, embedder_loader=FakeEmbedderLoader())
    inbox.add(database_of(client), "a.jpg", taken_at=DAY)
    with database_of(client).session() as session:
        # 0,7 de voto resolve com o corte 0,65 que a rodada concluída dá.
        add_run(session, status="done", confident=30, wrong=10)

    start(client, **LEVEL_ZERO)
    wait_for_job(client)

    assert results(client)["a.jpg"].group.tag == NATAL
    with database_of(client).session() as session:
        assert session.query(ClassificationGroup).filter_by(level=0).count() == 1
