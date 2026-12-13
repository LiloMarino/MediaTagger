from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.inventory.models import DuplicateRound
from backend.jobs import Job
from backend.state import utc_now
from helpers import add_duplicate_mark
from test_move_duplicates import Env
from test_review import PRAIA, Review, make_inbox
from test_trash import three_in_the_trash

FLOW = "/api/flow"


@pytest.fixture
def env(app_dirs: Path) -> Env:
    workspace = Env(app_dirs)
    workspace.configure(digikam=False)
    return workspace


def test_the_flow_of_an_empty_app_is_all_zeros(client: TestClient) -> None:
    assert client.get(FLOW).json() == {
        "inbox": 0,
        "inbox_photos": 0,
        "inbox_videos": 0,
        "inbox_others": 0,
        "duplicates": None,
        "duplicates_exact": None,
        "duplicates_perceptual": None,
        "cleanup": 0,
        "waiting": 0,
        "classifying": None,
        "eligible": 0,
        "answered": 0,
        "suggestion": 0,
        "new_tag": 0,
        "none_of_these": 0,
        "failed": 0,
        "to_review": 0,
        "review_answered": 0,
        "ready": 0,
        "approved": 0,
        "rejected": 0,
        "trash": 0,
    }


def test_the_flow_counts_each_stage_like_the_summaries_of_its_screens(
    client: TestClient, app_dirs: Path
) -> None:
    review = Review(client, make_inbox(app_dirs))
    review.photo("a.jpg")
    edited = review.photo("b.jpg")
    approved = review.photo("c.jpg")
    rejected = review.photo("d.jpg")
    marked = review.photo("e.jpg")
    review.photo("sem-resposta.jpg", status=None)
    review.inbox.add(review.database, "filme.mp4", kind="video")
    review.tags("replace", review.ids(edited), [PRAIA])
    review.act("approve", review.ids(approved))
    review.act("reject", review.ids(rejected))
    with review.database.session() as session:
        add_duplicate_mark(
            session,
            item_id=marked,
            original_path="x.jpg",
            original_location="inbox",
            kind="exact",
            distance=0,
        )
        session.add(DuplicateRound(library_compared=False, finished_at=utc_now()))
        session.commit()

    flow = client.get(FLOW).json()
    summaries = {
        "inventory": client.get("/api/inventory/summary").json(),
        "classification": client.get("/api/classification/summary").json(),
        "review": client.get("/api/review/summary").json(),
    }

    assert flow["inbox"] == summaries["inventory"]["photos"] + summaries["inventory"]["videos"]
    assert flow["inbox"] == 7
    assert flow["duplicates"] == 1
    assert flow["waiting"] == summaries["classification"]["waiting"] == 2
    assert (
        flow["to_review"] == summaries["review"]["to_review"] + summaries["review"]["edited"] == 2
    )
    assert flow["ready"] == summaries["review"]["approved"] + summaries["review"]["rejected"] == 2
    assert flow["classifying"] is None
    # O que o Início mostra vem do mesmo retorno.
    inventory, classification, reviewed = summaries.values()
    assert (flow["inbox_photos"], flow["inbox_videos"]) == (
        inventory["photos"],
        inventory["videos"],
    )
    assert flow["inbox_others"] == inventory["others"]
    assert flow["duplicates_exact"] == 1
    assert flow["duplicates_perceptual"] == 0
    assert flow["eligible"] == classification["eligible"]
    assert flow["answered"] == (
        classification["suggestion"] + classification["new_tag"] + classification["none_of_these"]
    )
    assert flow["failed"] == classification["failed"]
    assert flow["review_answered"] == reviewed["answered"]
    assert (flow["approved"], flow["rejected"]) == (reviewed["approved"], reviewed["rejected"])


def test_the_flow_shows_the_progress_of_a_running_classification(client: TestClient) -> None:
    with client.app.state.database.session() as session:  # type: ignore[attr-defined]
        session.add(
            Job(
                kind="classification",
                subject_id=None,
                status="running",
                done=3,
                total=8,
                phase=None,
                error=None,
                stop_reason=None,
                notice=None,
                started_at=utc_now(),
                finished_at=None,
            )
        )
        session.commit()

    assert client.get(FLOW).json()["classifying"] == {"done": 3, "total": 8}


def test_the_flow_counts_the_media_in_the_trash(env, make_client) -> None:
    client, _, _ = three_in_the_trash(env, make_client)

    assert client.get(FLOW).json()["trash"] == client.get("/api/trash/items").json()["media"] == 3
