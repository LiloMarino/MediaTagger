from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from helpers import ORIGIN, add_tag, digikam_connection
from mediatagger.classification.models import ClassificationResult, Event, EventMember
from mediatagger.config import EventsConfig, load_config, save_config
from mediatagger.inventory.models import DuplicateMark, InventoryItem
from mediatagger.review.models import EventReview, PhotoReview
from mediatagger.review.service import ReviewOutcome, review_outcome
from mediatagger.state import StateDatabase, utc_now
from test_classification_batch import NATAL, Inbox, database_of

SUMMARY = "/api/review/summary"
GROUPS = "/api/review/groups"
PHOTOS = "/api/review/photos"
PRAIA = "Lugar/Praia"
SERRA = "Lugar/Serra"
DAY_ONE = datetime(2024, 12, 24, 19, 0)
DAY_TWO = datetime(2024, 12, 26, 10, 0)


def make_inbox(root: Path) -> Inbox:
    inbox = Inbox(root)
    with digikam_connection(inbox.digikam) as connection:
        add_tag(connection, 3, 0, "Lugar")
        add_tag(connection, 4, 3, "Praia")
        add_tag(connection, 5, 3, "Serra")
    inbox.save_config()
    config = load_config()
    config.events = EventsConfig(branch="Evento")
    save_config(config)
    return inbox


@pytest.fixture
def inbox(app_dirs: Path) -> Inbox:
    return make_inbox(app_dirs)


class Review:
    """O app com fotos sintéticas, respostas do modelo gravadas e eventos montados à mão."""

    def __init__(self, client: TestClient, inbox: Inbox) -> None:
        self.client = client
        self.inbox = inbox
        self.database: StateDatabase = database_of(client)
        self._events = 0

    def photo(
        self,
        name: str,
        status: str | None = "suggestion",
        tags: list[str] | None = None,
        *,
        reason: str | None = None,
    ) -> int:
        """Uma foto elegível; sem `status`, ela fica sem resposta do modelo."""
        item_id = self.inbox.add(self.database, name)
        if status is not None:
            self.answer(item_id, status, [NATAL] if tags is None else tags, reason=reason)
        return item_id

    def answer(
        self, item_id: int, status: str, tags: list[str], *, reason: str | None = None
    ) -> None:
        with self.database.session() as session:
            item = session.get(InventoryItem, item_id)
            assert item is not None
            session.query(ClassificationResult).filter_by(item_id=item_id).delete()
            session.add(
                ClassificationResult(
                    item_id=item_id,
                    content_hash=item.content_hash,
                    status=status,
                    suggested_tags=tags,
                    description=None,
                    failure_reason=reason,
                    model="um-modelo",
                    classified_at=utc_now(),
                )
            )
            session.commit()

    def event(
        self,
        item_ids: list[int],
        *,
        starts_at: datetime = DAY_ONE,
        status: str | None = "suggestion",
        event_type: str | None = "Natal",
        is_new: bool = False,
        suggested_name: str | None = None,
        reason: str | None = None,
    ) -> int:
        self._events += 1
        with self.database.session() as session:
            event = Event(
                signature=f"assinatura-{self._events}",
                starts_at=starts_at,
                ends_at=starts_at + timedelta(hours=1),
                photo_count=len(item_ids),
                status=status,
                event_type=event_type,
                is_new=is_new,
                suggested_name=suggested_name,
                failure_reason=reason,
            )
            session.add(event)
            session.flush()
            session.add_all(EventMember(event_id=event.id, item_id=i) for i in item_ids)
            session.commit()
            return event.id

    def post(self, path: str, body: dict[str, Any]) -> Any:
        return self.client.post(f"/api/review{path}", json=body, headers=ORIGIN)

    def act(self, action: str, target: dict[str, Any], **extra: Any) -> dict[str, Any]:
        response = self.post(f"/{action}", {"target": target, **extra})
        assert response.status_code == 200, response.text
        return response.json()

    def ids(self, *item_ids: int) -> dict[str, Any]:
        return {"item_ids": list(item_ids)}

    def tags(self, mode: str, target: dict[str, Any], tags: list[str]) -> dict[str, Any]:
        return self.act("tags", target, mode=mode, tags=tags)

    def groups(self, review_filter: str = "pending") -> list[dict[str, Any]]:
        response = self.client.get(GROUPS, params={"filter": review_filter})
        assert response.status_code == 200
        return response.json()["groups"]

    def group(self, key: str, review_filter: str = "pending") -> dict[str, Any]:
        return next(group for group in self.groups(review_filter) if group["key"] == key)

    def photos(
        self, key: str, review_filter: str = "pending", offset: int = 0, limit: int = 60
    ) -> dict[str, Any]:
        response = self.client.get(
            PHOTOS, params={"group": key, "filter": review_filter, "offset": offset, "limit": limit}
        )
        assert response.status_code == 200, response.text
        return response.json()

    def states(self, key: str, review_filter: str = "pending") -> dict[str, str]:
        page = self.photos(key, review_filter)
        return {Path(photo["relative_path"]).name: photo["state"] for photo in page["items"]}

    def outcome(self) -> ReviewOutcome:
        with self.database.session() as session:
            return review_outcome(session)


@pytest.fixture
def review(client: TestClient, inbox: Inbox) -> Review:
    return Review(client, inbox)


# --- quem entra na revisão ---------------------------------------------------------------------


def test_only_photos_with_a_current_answer_enter(review: Review) -> None:
    answered = review.photo("a.jpg")
    review.photo("sem-resposta.jpg", status=None)
    stale = review.photo("velha.jpg")
    with review.database.session() as session:
        item = session.get(InventoryItem, stale)
        assert item is not None
        item.content_hash = "conteudo-novo"
        session.commit()
    video = review.inbox.add(review.database, "filme.mp4", kind="video")
    review.answer(video, "suggestion", [NATAL])

    summary = review.client.get(SUMMARY).json()

    assert summary["answered"] == 1
    assert summary["eligible"] == 3
    assert summary["waiting"] == 2
    page = review.photos(f"tag:{NATAL}")
    assert [photo["item_id"] for photo in page["items"]] == [answered]


def test_a_marked_duplicate_stays_out_and_an_unmarked_one_enters(review: Review) -> None:
    kept = review.photo("a.jpg")
    marked = review.photo("b.jpg")
    with review.database.session() as session:
        session.add(
            DuplicateMark(
                item_id=marked,
                original_path="x.jpg",
                original_location="inbox",
                kind="exact",
                distance=0,
            )
        )
        session.commit()

    page = review.photos(f"tag:{NATAL}")

    assert [photo["item_id"] for photo in page["items"]] == [kept]


# --- os grupos ---------------------------------------------------------------------------------


def test_groups_come_in_order_event_tag_none_of_these_failure(review: Review) -> None:
    in_late_event = [review.photo("e2-1.jpg"), review.photo("e2-2.jpg", tags=[PRAIA])]
    in_early_event = [review.photo("e1-1.jpg", status="none_of_these", tags=[])]
    late = review.event(in_late_event, starts_at=DAY_TWO)
    early = review.event(in_early_event, starts_at=DAY_ONE)
    review.photo("serra.jpg", tags=[SERRA, NATAL])
    review.photo("praia.jpg", tags=[PRAIA, SERRA])
    review.photo("natal.jpg", tags=[NATAL])
    review.photo("nenhuma.jpg", status="none_of_these", tags=[])
    review.photo("falha.jpg", status="failure", tags=[], reason="resposta fora do esquema")

    groups = review.groups()

    assert [group["key"] for group in groups] == [
        f"event:{early}",
        f"event:{late}",
        f"tag:{NATAL}",
        f"tag:{PRAIA}",
        f"tag:{SERRA}",
        "none_of_these",
        "failure",
    ]
    assert [group["total"] for group in groups] == [1, 2, 1, 1, 1, 1, 1]
    assert groups[0]["event"]["event_type"] == "Natal"
    assert groups[2]["tag"] == NATAL


def test_a_photo_in_an_event_belongs_only_to_the_event(review: Review) -> None:
    inside = review.photo("dentro.jpg")
    review.photo("fora.jpg")
    event_id = review.event([inside])

    assert review.photos(f"event:{event_id}")["total"] == 1
    assert review.photos(f"tag:{NATAL}")["total"] == 1


def test_a_photo_group_only_shows_unanswered_members_of_the_event_as_missing(
    review: Review,
) -> None:
    answered = review.photo("a.jpg")
    waiting = review.photo("b.jpg", status=None)
    event_id = review.event([answered, waiting])

    group = review.group(f"event:{event_id}")

    assert group["total"] == 1


def test_the_filter_picks_the_groups_that_have_photos_in_that_state(review: Review) -> None:
    approved = review.photo("a.jpg", tags=[PRAIA])
    review.photo("b.jpg", tags=[SERRA])
    rejected = review.photo("c.jpg", tags=[NATAL])
    review.act("approve", review.ids(approved))
    review.act("reject", review.ids(rejected))

    assert [group["key"] for group in review.groups("pending")] == [f"tag:{SERRA}"]
    assert [group["key"] for group in review.groups("approved")] == [f"tag:{PRAIA}"]
    assert [group["key"] for group in review.groups("rejected")] == [f"tag:{NATAL}"]


def test_an_unknown_group_key_is_a_400(review: Review) -> None:
    response = review.client.get(PHOTOS, params={"group": "lixo"})

    assert response.status_code == 400


# --- as fotos de um grupo ----------------------------------------------------------------------


def test_photos_come_in_pages_by_path(review: Review) -> None:
    for index in range(5):
        review.photo(f"foto{index}.jpg")

    first = review.photos(f"tag:{NATAL}", limit=2)
    last = review.photos(f"tag:{NATAL}", offset=4, limit=2)

    assert first["total"] == 5
    assert [Path(p["relative_path"]).name for p in first["items"]] == ["foto0.jpg", "foto1.jpg"]
    assert [Path(p["relative_path"]).name for p in last["items"]] == ["foto4.jpg"]


def test_a_photo_shows_the_suggestion_and_the_failure_reason(review: Review) -> None:
    review.photo("a.jpg", tags=[PRAIA, SERRA])
    review.photo("b.jpg", status="failure", tags=[], reason="a foto não abriu")

    suggestion = review.photos(f"tag:{PRAIA}")["items"][0]
    failure = review.photos("failure")["items"][0]

    assert suggestion["suggested_tags"] == [PRAIA, SERRA]
    assert suggestion["tags"] == [PRAIA, SERRA]
    assert suggestion["state"] == "to_review"
    assert failure["failure_reason"] == "a foto não abriu"


# --- as ações sobre as fotos -------------------------------------------------------------------


def test_approving_keeps_the_suggested_tags(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA, SERRA])

    result = review.act("approve", review.ids(item))

    assert result == {"changed": 1, "skipped": 0, "event_approved": False}
    outcome = review.outcome()
    assert [(a.item_id, a.tags) for a in outcome.approved] == [(item, (PRAIA, SERRA))]


def test_a_photo_with_none_of_these_or_a_failure_is_approved_without_tags(review: Review) -> None:
    none = review.photo("a.jpg", status="none_of_these", tags=[])
    failed = review.photo("b.jpg", status="failure", tags=[], reason="falhou")

    review.act("approve", review.ids(none, failed))

    outcome = review.outcome()
    assert sorted((a.item_id, a.tags) for a in outcome.approved) == [(none, ()), (failed, ())]


def test_a_failure_can_get_tags_by_editing_before_approving(review: Review) -> None:
    failed = review.photo("b.jpg", status="failure", tags=[], reason="falhou")

    review.tags("add", review.ids(failed), [PRAIA])
    assert review.states("failure") == {"b.jpg": "edited"}
    review.act("approve", review.ids(failed))

    assert [a.tags for a in review.outcome().approved] == [(PRAIA,)]


def test_replace_add_and_remove_tags(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])
    other = review.photo("b.jpg", tags=[PRAIA, SERRA])
    both = review.ids(item, other)

    review.tags("add", both, [NATAL])
    after_add = {p["item_id"]: p["tags"] for p in review.photos(f"tag:{PRAIA}")["items"]}
    review.tags("remove", both, [PRAIA])
    after_remove = {p["item_id"]: p["tags"] for p in review.photos(f"tag:{PRAIA}")["items"]}
    review.tags("replace", review.ids(item), [SERRA, NATAL])
    after_replace = {p["item_id"]: p["tags"] for p in review.photos(f"tag:{PRAIA}")["items"]}

    assert after_add == {item: [PRAIA, NATAL], other: [PRAIA, SERRA, NATAL]}
    assert after_remove == {item: [NATAL], other: [SERRA, NATAL]}
    assert after_replace == {item: [SERRA, NATAL], other: [SERRA, NATAL]}
    assert set(review.states(f"tag:{PRAIA}").values()) == {"edited"}


def test_a_change_that_leaves_the_tags_alone_does_not_touch_the_photo(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])
    review.act("approve", review.ids(item))

    result = review.tags("add", review.ids(item), [PRAIA])

    assert result["changed"] == 0
    assert review.states(f"tag:{PRAIA}", "approved") == {"a.jpg": "approved"}


def test_editing_an_approved_photo_sends_it_back_to_edited(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])
    review.act("approve", review.ids(item))

    review.tags("add", review.ids(item), [SERRA])

    assert review.states(f"tag:{PRAIA}") == {"a.jpg": "edited"}
    assert review.outcome().approved == []


def test_replace_can_empty_the_list(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])

    review.tags("replace", review.ids(item), [])
    review.act("approve", review.ids(item))

    assert [a.tags for a in review.outcome().approved] == [()]


def test_a_tag_outside_the_digikam_tree_is_a_400(review: Review) -> None:
    item = review.photo("a.jpg")

    response = review.post(
        "/tags", {"target": review.ids(item), "mode": "add", "tags": ["Lugar/Marte"]}
    )

    assert response.status_code == 400
    assert "Lugar/Marte" in response.json()["detail"]
    assert review.states(f"tag:{NATAL}") == {"a.jpg": "to_review"}


def test_reject_and_revert(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])

    review.act("reject", review.ids(item))
    assert review.states(f"tag:{PRAIA}", "rejected") == {"a.jpg": "rejected"}
    assert review.outcome().rejected == [item]

    result = review.act("revert", review.ids(item))
    assert result["changed"] == 1
    assert review.states(f"tag:{PRAIA}") == {"a.jpg": "to_review"}
    assert review.outcome().rejected == []


def test_revert_drops_the_edited_tags(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])
    review.tags("replace", review.ids(item), [SERRA])

    review.act("revert", review.ids(item))

    photo = review.photos(f"tag:{PRAIA}")["items"][0]
    assert photo["tags"] == [PRAIA]
    with review.database.session() as session:
        assert session.scalars(select(PhotoReview)).all() == []


def test_a_rejected_photo_ignores_approval_and_tag_changes(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])
    review.act("reject", review.ids(item))

    approved = review.act("approve", review.ids(item))
    changed = review.tags("add", review.ids(item), [SERRA])

    assert approved == {"changed": 0, "skipped": 1, "event_approved": False}
    assert changed == {"changed": 0, "skipped": 1, "event_approved": False}
    assert review.states(f"tag:{PRAIA}", "rejected") == {"a.jpg": "rejected"}


def test_approving_the_group_uses_the_edited_tags_and_leaves_rejected_alone(
    review: Review,
) -> None:
    plain = review.photo("a.jpg", tags=[PRAIA])
    edited = review.photo("b.jpg", tags=[PRAIA])
    rejected = review.photo("c.jpg", tags=[PRAIA])
    review.tags("replace", review.ids(edited), [SERRA])
    review.act("reject", review.ids(rejected))

    result = review.act("approve", {"group": f"tag:{PRAIA}"})

    assert result["changed"] == 2
    assert result["skipped"] == 0
    outcome = review.outcome()
    assert sorted((a.item_id, a.tags) for a in outcome.approved) == [
        (plain, (PRAIA,)),
        (edited, (SERRA,)),
    ]
    assert outcome.rejected == [rejected]


def test_a_whole_group_selection_reaches_the_photos_of_other_pages(review: Review) -> None:
    for index in range(70):
        review.photo(f"f{index:02d}.jpg", tags=[PRAIA])

    result = review.tags("add", {"group": f"tag:{PRAIA}"}, [SERRA])

    assert result["changed"] == 70
    assert review.photos(f"tag:{PRAIA}", limit=1)["total"] == 70


def test_the_action_needs_exactly_one_scope(review: Review) -> None:
    both = review.post("/approve", {"target": {"group": "failure", "item_ids": [1]}})
    neither = review.post("/approve", {"target": {}})

    assert both.status_code == 422
    assert neither.status_code == 422


# --- a revisão vence quando a resposta muda ----------------------------------------------------


@pytest.mark.parametrize(
    ("status", "tags"),
    [("suggestion", [SERRA]), ("none_of_these", []), ("failure", [])],
    ids=["tags", "status-none", "status-failure"],
)
def test_a_new_answer_sends_the_photo_back_to_review(
    review: Review, status: str, tags: list[str]
) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])
    review.tags("replace", review.ids(item), [NATAL])
    review.act("approve", review.ids(item))

    review.answer(item, status, tags, reason="falhou" if status == "failure" else None)

    assert review.outcome().approved == []
    key = {"suggestion": f"tag:{SERRA}", "none_of_these": "none_of_these", "failure": "failure"}[
        status
    ]
    photo = review.photos(key)["items"][0]
    assert photo["state"] == "to_review"
    assert photo["tags"] == tags


def test_the_same_answer_again_keeps_the_review(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])
    review.act("approve", review.ids(item))

    review.answer(item, "suggestion", [PRAIA])

    assert [a.item_id for a in review.outcome().approved] == [item]


def test_new_content_sends_the_photo_back_to_review(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])
    review.act("approve", review.ids(item))
    with review.database.session() as session:
        item_row = session.get(InventoryItem, item)
        assert item_row is not None
        item_row.content_hash = "conteudo-novo"
        session.commit()

    assert review.outcome().approved == []
    review.answer(item, "suggestion", [PRAIA])
    assert review.states(f"tag:{PRAIA}") == {"a.jpg": "to_review"}


def test_a_stale_row_is_replaced_when_the_photo_is_reviewed_again(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])
    review.act("approve", review.ids(item))
    review.answer(item, "suggestion", [SERRA])

    review.act("approve", review.ids(item))

    with review.database.session() as session:
        rows = session.scalars(select(PhotoReview)).all()
        assert [(row.state, row.answer_tags) for row in rows] == [("approved", [SERRA])]


# --- o evento ----------------------------------------------------------------------------------


def event_action(review: Review, event_id: int, action: str, name: str | None = None) -> Any:
    return review.post(f"/events/{event_id}", {"action": action, "name": name})


def event_header(review: Review, event_id: int) -> dict[str, Any]:
    """O cabeçalho do evento, no filtro em que o grupo aparece."""
    key = f"event:{event_id}"
    for review_filter in ("pending", "approved"):
        group = next((g for g in review.groups(review_filter) if g["key"] == key), None)
        if group is not None:
            return group["event"]
    raise AssertionError(f"o grupo {key} não aparece em nenhum filtro")


def test_approving_the_event_suggestion_writes_the_full_tag_path(review: Review) -> None:
    event_id = review.event([review.photo("a.jpg")])

    response = event_action(review, event_id, "approve_suggestion")

    assert response.status_code == 200
    assert response.json()["decision"] == {
        "state": "approved",
        "tag_path": NATAL,
        "is_new": False,
    }


def test_the_event_suggestion_of_a_new_type_is_marked_as_new(review: Review) -> None:
    event_id = review.event(
        [review.photo("a.jpg")], event_type=None, is_new=True, suggested_name="Páscoa"
    )

    decision = event_action(review, event_id, "approve_suggestion").json()["decision"]

    assert decision == {"state": "approved", "tag_path": "Evento/Páscoa", "is_new": True}


def test_a_suggested_name_that_already_exists_becomes_that_child(review: Review) -> None:
    event_id = review.event(
        [review.photo("a.jpg")], event_type=None, is_new=True, suggested_name="Natal"
    )

    decision = event_action(review, event_id, "approve_suggestion").json()["decision"]

    assert decision == {"state": "approved", "tag_path": NATAL, "is_new": False}


def test_choosing_another_existing_type(review: Review) -> None:
    with digikam_connection(review.inbox.digikam) as connection:
        add_tag(connection, 6, 1, "Aniversário")
    event_id = review.event([review.photo("a.jpg")])

    decision = event_action(review, event_id, "set_type", "Aniversário").json()["decision"]

    assert decision == {"state": "approved", "tag_path": "Evento/Aniversário", "is_new": False}


def test_typing_a_new_name_strips_it_and_marks_it_as_new(review: Review) -> None:
    event_id = review.event([review.photo("a.jpg")])

    decision = event_action(review, event_id, "set_type", "  Formatura ").json()["decision"]

    assert decision == {"state": "approved", "tag_path": "Evento/Formatura", "is_new": True}


@pytest.mark.parametrize("name", ["", "   ", "Dia/Noite", "x" * 61])
def test_an_invalid_event_name_is_a_400(review: Review, name: str) -> None:
    event_id = review.event([review.photo("a.jpg")])

    response = event_action(review, event_id, "set_type", name)

    assert response.status_code == 400
    assert event_header(review, event_id)["decision"] is None


def test_a_name_of_60_characters_is_valid(review: Review) -> None:
    event_id = review.event([review.photo("a.jpg")])

    response = event_action(review, event_id, "set_type", "x" * 60)

    assert response.status_code == 200


def test_a_failed_event_has_no_suggestion_to_approve(review: Review) -> None:
    event_id = review.event(
        [review.photo("a.jpg")], status="failure", event_type=None, reason="fora do esquema"
    )

    refused = event_action(review, event_id, "approve_suggestion")
    chosen = event_action(review, event_id, "set_type", "Natal")

    assert refused.status_code == 400
    assert chosen.status_code == 200


def test_no_event_leaves_the_photos_without_the_event_tag(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])
    event_id = review.event([item])
    event_action(review, event_id, "no_event")
    review.act("approve", review.ids(item))

    assert event_header(review, event_id)["decision"] == {
        "state": "no_event",
        "tag_path": None,
        "is_new": False,
    }
    assert [a.tags for a in review.outcome().approved] == [(PRAIA,)]


def test_reverting_the_event_clears_the_decision(review: Review) -> None:
    event_id = review.event([review.photo("a.jpg")])
    event_action(review, event_id, "approve_suggestion")

    event_action(review, event_id, "revert")

    assert event_header(review, event_id)["decision"] is None


def test_the_event_review_is_separate_from_the_photo_review(review: Review) -> None:
    item = review.photo("a.jpg")
    event_id = review.event([item])

    event_action(review, event_id, "approve_suggestion")

    assert review.states(f"event:{event_id}") == {"a.jpg": "to_review"}
    review.act("approve", review.ids(item))
    event_action(review, event_id, "revert")
    assert review.states(f"event:{event_id}", "approved") == {"a.jpg": "approved"}


def test_an_unknown_event_is_a_404(review: Review) -> None:
    assert event_action(review, 999, "no_event").status_code == 404


def test_the_event_actions_need_the_event_branch_in_the_tree(review: Review) -> None:
    event_id = review.event([review.photo("a.jpg")])
    config = load_config()
    config.events = EventsConfig(branch="Nao/Existe")
    save_config(config)

    assert event_action(review, event_id, "approve_suggestion").status_code == 400
    assert event_action(review, event_id, "no_event").status_code == 200


def test_the_final_tags_are_the_photo_tags_plus_the_approved_event_tag(review: Review) -> None:
    first = review.photo("a.jpg", tags=[PRAIA])
    second = review.photo("b.jpg", tags=[PRAIA, NATAL])
    alone = review.photo("c.jpg", tags=[SERRA])
    event_id = review.event([first, second])
    event_action(review, event_id, "approve_suggestion")
    review.act("approve", review.ids(first, second, alone))

    outcome = review.outcome()

    assert {a.item_id: a.tags for a in outcome.approved} == {
        first: (PRAIA, NATAL),
        second: (PRAIA, NATAL),
        alone: (SERRA,),
    }
    assert outcome.new_event_tags == []


def test_a_new_event_tag_is_counted_once_for_the_final_write(review: Review) -> None:
    first = review.photo("a.jpg", tags=[PRAIA])
    second = review.photo("b.jpg", tags=[PRAIA])
    event_id = review.event([first, second])
    event_action(review, event_id, "set_type", "Formatura")
    review.act("approve", review.ids(first, second))

    outcome = review.outcome()

    assert outcome.new_event_tags == ["Evento/Formatura"]
    assert [a.tags for a in outcome.approved] == [
        (PRAIA, "Evento/Formatura"),
        (PRAIA, "Evento/Formatura"),
    ]


def test_an_event_decision_does_not_count_for_photos_not_approved(review: Review) -> None:
    item = review.photo("a.jpg")
    event_id = review.event([item])
    event_action(review, event_id, "approve_suggestion")

    assert review.outcome().approved == []
    assert review.outcome().new_event_tags == []


def test_approving_the_event_group_approves_the_event_too(review: Review) -> None:
    items = [review.photo("a.jpg", tags=[PRAIA]), review.photo("b.jpg", tags=[PRAIA])]
    event_id = review.event(items)

    result = review.act("approve", {"group": f"event:{event_id}"})

    assert result["event_approved"] is True
    assert event_header(review, event_id)["decision"]["tag_path"] == NATAL
    assert [a.tags for a in review.outcome().approved] == [(PRAIA, NATAL), (PRAIA, NATAL)]


def test_approving_the_event_group_keeps_a_decision_already_made(review: Review) -> None:
    event_id = review.event([review.photo("a.jpg")])
    event_action(review, event_id, "set_type", "Formatura")

    result = review.act("approve", {"group": f"event:{event_id}"})

    assert result["event_approved"] is False
    assert event_header(review, event_id)["decision"]["tag_path"] == "Evento/Formatura"


def test_approving_the_group_of_a_failed_event_approves_only_the_photos(review: Review) -> None:
    event_id = review.event(
        [review.photo("a.jpg", tags=[PRAIA])], status="failure", event_type=None, reason="falhou"
    )

    result = review.act("approve", {"group": f"event:{event_id}"})

    assert result == {"changed": 1, "skipped": 0, "event_approved": False}
    assert event_header(review, event_id)["decision"] is None


def test_approving_the_event_group_works_without_an_event_branch(review: Review) -> None:
    event_id = review.event([review.photo("a.jpg", tags=[PRAIA])])
    config = load_config()
    config.events = EventsConfig(branch=None)
    save_config(config)

    result = review.act("approve", {"group": f"event:{event_id}"})

    assert result["changed"] == 1
    assert result["event_approved"] is False


def test_approving_selected_photos_of_an_event_does_not_approve_the_event(review: Review) -> None:
    item = review.photo("a.jpg")
    event_id = review.event([item])

    result = review.act("approve", review.ids(item))

    assert result["event_approved"] is False
    assert event_header(review, event_id)["decision"] is None


def test_a_regrouped_event_goes_back_to_review(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])
    event_id = review.event([item])
    event_action(review, event_id, "approve_suggestion")
    review.act("approve", review.ids(item))

    with review.database.session() as session:
        event = session.get(Event, event_id)
        assert event is not None
        event.signature = "outra-assinatura"
        session.commit()

    assert event_header(review, event_id)["decision"] is None
    assert [a.tags for a in review.outcome().approved] == [(PRAIA,)]


@pytest.mark.parametrize(
    "change",
    [
        {"status": "failure", "event_type": None, "failure_reason": "falhou"},
        {"event_type": "Outro"},
        {"is_new": True, "event_type": None, "suggested_name": "Páscoa"},
    ],
    ids=["status", "type", "suggested-name"],
)
def test_an_event_answered_again_goes_back_to_review(
    review: Review, change: dict[str, Any]
) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])
    event_id = review.event([item])
    event_action(review, event_id, "approve_suggestion")
    review.act("approve", review.ids(item))
    assert [a.tags for a in review.outcome().approved] == [(PRAIA, NATAL)]

    with review.database.session() as session:
        event = session.get(Event, event_id)
        assert event is not None
        for field, value in change.items():
            setattr(event, field, value)
        session.commit()

    assert event_header(review, event_id)["decision"] is None
    assert [a.tags for a in review.outcome().approved] == [(PRAIA,)]


def test_an_event_decision_is_kept_by_signature_and_replaced_on_a_new_decision(
    review: Review,
) -> None:
    event_id = review.event([review.photo("a.jpg")])
    event_action(review, event_id, "approve_suggestion")
    event_action(review, event_id, "set_type", "Formatura")

    with review.database.session() as session:
        rows = session.scalars(select(EventReview)).all()
        assert [(row.signature, row.tag_path) for row in rows] == [
            ("assinatura-1", "Evento/Formatura")
        ]


def test_the_summary_counts_each_state(review: Review) -> None:
    ids = [review.photo(f"f{index}.jpg", tags=[PRAIA]) for index in range(4)]
    review.photo("sem-resposta.jpg", status=None)
    review.tags("add", review.ids(ids[1]), [SERRA])
    review.act("approve", review.ids(ids[2]))
    review.act("reject", review.ids(ids[3]))

    summary = review.client.get(SUMMARY).json()

    assert summary == {
        "eligible": 5,
        "waiting": 1,
        "answered": 4,
        "to_review": 1,
        "edited": 1,
        "approved": 1,
        "rejected": 1,
    }
