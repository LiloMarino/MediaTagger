import itertools
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.classification.grouping import group_signature
from backend.classification.models import ClassificationGroup, GroupMember
from backend.inventory.models import InventoryItem
from backend.review.models import PhotoReview
from backend.review.service import ReviewOutcome, group_key, review_outcome
from backend.state import StateDatabase, utc_now
from helpers import ORIGIN, add_duplicate_mark, add_tag, digikam_connection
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
        add_tag(connection, 6, 3, "Serra")
    inbox.save_config()
    return inbox


@pytest.fixture
def inbox(app_dirs: Path) -> Inbox:
    return make_inbox(app_dirs)


class Review:
    """O app com fotos sintéticas e respostas do modelo gravadas à mão: cada resposta é um grupo
    pelo tempo, de uma foto ou de várias."""

    def __init__(self, client: TestClient, inbox: Inbox) -> None:
        self.client = client
        self.inbox = inbox
        self.database: StateDatabase = database_of(client)
        self._groups = 0

    def photo(
        self,
        name: str,
        status: str | None = "suggestion",
        tags: list[str] | None = None,
        *,
        reason: str | None = None,
        taken_at: datetime | None = None,
        undated: bool = False,
    ) -> int:
        """Uma foto elegível, num grupo só dela. Em `tags`, a primeira é a do grupo e a segunda a
        de conteúdo; sem `status`, a foto fica sem resposta do modelo."""
        item_id = self.inbox.add(self.database, name, taken_at=taken_at, undated=undated)
        if status is not None:
            self.answer(item_id, status, [NATAL] if tags is None else tags, reason=reason)
        return item_id

    def answer(
        self, item_id: int, status: str, tags: list[str], *, reason: str | None = None
    ) -> str:
        """A resposta do modelo para o grupo da foto, no formato antigo de `status` e `tags`."""
        outcome = {"suggestion": "tag", "none_of_these": "none_of_these", "failure": "failure"}[
            status
        ]
        return self.answer_group(
            [item_id],
            outcome=outcome,
            tag=tags[0] if outcome == "tag" and tags else None,
            content_tags={item_id: tags[1]} if len(tags) > 1 else None,
            reason=reason,
        )

    def answer_group(
        self,
        item_ids: list[int],
        *,
        outcome: str | None = "tag",
        tag: str | None = NATAL,
        new_tag: tuple[str, str] | None = None,
        content_tags: dict[int, str] | None = None,
        description: str | None = "Um grupo.",
        reason: str | None = None,
        candidates: list[dict[str, Any]] | None = None,
        attention: str | None = None,
        kind: str = "existing",
        missing: str = "",
        guesses: list[str] | None = None,
        alternatives: list[str] | None = None,
        ideal_tag: str | None = None,
        level: int | None = None,
        answered: bool = True,
    ) -> str:
        """Grava (ou regrava) o grupo das fotos com a resposta do modelo e devolve a chave dele."""
        content_tags = content_tags or {}
        with self.database.session() as session:
            items = [session.get(InventoryItem, item_id) for item_id in item_ids]
            assert all(item is not None for item in items)
            dates = [i.taken_at for i in items if i is not None and i.taken_at is not None]
            members = session.scalars(
                select(GroupMember).where(GroupMember.item_id.in_(item_ids))
            ).all()
            group = session.get(ClassificationGroup, members[0].group_id) if members else None
            if group is None:
                self._groups += 1
                group = ClassificationGroup(signature=f"assinatura-{self._groups}", media_count=0)
                session.add(group)
            ordered = sorted(
                (i for i in items if i is not None),
                key=lambda i: (i.taken_at is None, i.taken_at or datetime.min, i.id),
            )
            group.signature = group_signature((i.id, i.content_hash or "") for i in ordered)
            group.starts_at = min(dates) if dates else None
            group.ends_at = max(dates) if dates else None
            group.media_count = len(item_ids)
            group.outcome = outcome
            group.tag = tag if outcome == "tag" else None
            group.new_branch = new_tag[0] if new_tag else None
            group.new_name = new_tag[1] if new_tag else None
            group.description = description
            group.failure_reason = reason
            group.candidates = candidates
            group.attention = attention
            group.kind = kind
            group.missing = missing
            group.guesses = guesses or []
            group.alternatives = alternatives or []
            group.ideal_tag = ideal_tag
            group.level = level
            group.confidence = "high"
            group.model = "um-modelo"
            group.calls = 1
            group.answered_at = utc_now() if answered else None
            session.flush()
            known = {member.item_id: member for member in members}
            for item in items:
                assert item is not None
                member = known.get(item.id)
                if member is None:
                    member = GroupMember(group_id=group.id, item_id=item.id)
                    session.add(member)
                member.group_id = group.id
                member.content_hash = item.content_hash or ""
                content_tag = content_tags.get(item.id)
                member.content_tag = content_tag
                member.suggested_tags = [
                    *([group.tag] if group.tag else []),
                    *([content_tag] if content_tag else []),
                ]
            session.commit()
            return group_key(group.id)

    def key(self, item_id: int) -> str:
        """A chave do grupo em que a foto está."""
        with self.database.session() as session:
            group_id = session.scalar(
                select(GroupMember.group_id).where(GroupMember.item_id == item_id)
            )
            assert group_id is not None
            return group_key(group_id)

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


def test_only_media_with_a_current_answer_enter(review: Review) -> None:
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

    assert summary["answered"] == 2
    assert summary["eligible"] == 4
    assert summary["waiting"] == 2
    page = review.photos(review.key(answered))
    assert [photo["item_id"] for photo in page["items"]] == [answered]


def test_a_group_the_model_has_not_answered_stays_out(review: Review) -> None:
    waiting = review.photo("a.jpg", status=None)
    review.answer_group([waiting], answered=False)

    assert review.groups() == []
    assert review.client.get(SUMMARY).json()["answered"] == 0


def test_a_marked_duplicate_stays_out_and_an_unmarked_one_enters(review: Review) -> None:
    kept = review.photo("a.jpg", status=None)
    marked = review.photo("b.jpg", status=None)
    key = review.answer_group([kept, marked])
    with review.database.session() as session:
        add_duplicate_mark(
            session,
            item_id=marked,
            original_path="x.jpg",
            original_location="inbox",
            kind="exact",
            distance=0,
        )
        session.commit()

    page = review.photos(key)

    assert [photo["item_id"] for photo in page["items"]] == [kept]


# --- os grupos ---------------------------------------------------------------------------------


def test_groups_come_in_time_order_with_the_undated_last(review: Review) -> None:
    late = review.photo("tarde.jpg", taken_at=DAY_TWO)
    undated = review.photo("sem-data.jpg", undated=True)
    early = review.photo("cedo.jpg", taken_at=DAY_ONE)

    groups = review.groups()

    assert [group["key"] for group in groups] == [review.key(i) for i in (early, late, undated)]
    assert [group["starts_at"] for group in groups][:2] == [
        DAY_ONE.isoformat(),
        DAY_TWO.isoformat(),
    ]
    assert groups[2]["starts_at"] is None


def test_a_group_shows_what_the_model_answered(review: Review) -> None:
    candidates = [{"tag": NATAL, "reasons": ["perto desta data em 2022 e 2023"], "share": None}]
    tagged = review.photo("a.jpg", taken_at=DAY_ONE)
    review.answer_group(
        [tagged],
        tag=PRAIA,
        description="Uma praia.",
        candidates=candidates,
        attention="Pouca confiança",
        alternatives=[NATAL],
    )
    new = review.photo("b.jpg", taken_at=DAY_TWO)
    review.answer_group([new], outcome="new", new_tag=("Evento", "Páscoa"), description="Ovos.")
    none = review.photo("c.jpg", status="none_of_these", tags=[], taken_at=datetime(2025, 1, 1))
    failed = review.photo("d.jpg", status="failure", tags=[], reason="fora do esquema")

    by_key = {group["key"]: group for group in review.groups()}

    first = by_key[review.key(tagged)]
    assert (first["outcome"], first["tag"], first["new_tag"]) == ("tag", PRAIA, None)
    assert first["description"] == "Uma praia."
    assert first["candidates"] == candidates
    assert (first["attention"], first["alternatives"]) == ("Pouca confiança", [NATAL])
    second = by_key[review.key(new)]
    assert (second["outcome"], second["tag"]) == ("new", None)
    assert second["new_tag"] == {"branch": "Evento", "name": "Páscoa"}
    assert by_key[review.key(none)]["outcome"] == "none_of_these"
    failure = by_key[review.key(failed)]
    assert (failure["outcome"], failure["failure_reason"]) == ("failure", "fora do esquema")


def test_a_group_counts_its_photos_by_state(review: Review) -> None:
    items = [review.photo(f"f{index}.jpg", status=None) for index in range(4)]
    key = review.answer_group(items, tag=PRAIA)
    review.tags("add", review.ids(items[1]), [SERRA])
    review.act("approve", review.ids(items[2]))
    review.act("reject", review.ids(items[3]))

    group = review.group(key)
    approved = review.group(key, "approved")
    rejected = review.group(key, "rejected")

    assert (group["to_review"], group["edited"], group["approved"], group["rejected"]) == (
        1,
        1,
        1,
        1,
    )
    assert group["total"] == 4
    assert (approved["key"], rejected["key"]) == (key, key)


def test_the_filter_picks_the_groups_that_have_photos_in_that_state(review: Review) -> None:
    approved = review.photo("a.jpg", tags=[PRAIA])
    pending = review.photo("b.jpg", tags=[SERRA])
    rejected = review.photo("c.jpg", tags=[NATAL])
    review.act("approve", review.ids(approved))
    review.act("reject", review.ids(rejected))

    assert [group["key"] for group in review.groups("pending")] == [review.key(pending)]
    assert [group["key"] for group in review.groups("approved")] == [review.key(approved)]
    assert [group["key"] for group in review.groups("rejected")] == [review.key(rejected)]


@pytest.mark.parametrize("key", ["lixo", "tag:Evento/Natal", "group:", "group:x"])
def test_an_unknown_group_key_is_a_400(review: Review, key: str) -> None:
    response = review.client.get(PHOTOS, params={"group": key})

    assert response.status_code == 400


# --- as fotos de um grupo ----------------------------------------------------------------------


def test_photos_come_in_pages_by_path(review: Review) -> None:
    items = [review.photo(f"foto{index}.jpg", status=None) for index in range(5)]
    key = review.answer_group(items)

    first = review.photos(key, limit=2)
    last = review.photos(key, offset=4, limit=2)

    assert first["total"] == 5
    assert [Path(p["relative_path"]).name for p in first["items"]] == ["foto0.jpg", "foto1.jpg"]
    assert [Path(p["relative_path"]).name for p in last["items"]] == ["foto4.jpg"]


def test_a_photo_shows_the_group_tag_the_content_tag_and_the_failure_reason(
    review: Review,
) -> None:
    tagged = review.photo("a.jpg", tags=[PRAIA, SERRA])
    failed = review.photo("b.jpg", status="failure", tags=[], reason="a foto não abriu")

    suggestion = review.photos(review.key(tagged))["items"][0]
    failure = review.photos(review.key(failed))["items"][0]

    assert suggestion["suggested_tags"] == [PRAIA, SERRA]
    assert suggestion["tags"] == [PRAIA, SERRA]
    assert suggestion["content_tag"] == SERRA
    assert suggestion["status"] == "tag"
    assert suggestion["state"] == "to_review"
    assert failure["failure_reason"] == "a foto não abriu"
    assert failure["status"] == "failure"


def test_only_the_photos_that_deviate_carry_a_content_tag(review: Review) -> None:
    plain = review.photo("a.jpg", status=None)
    outlier = review.photo("b.jpg", status=None)
    key = review.answer_group([plain, outlier], tag=PRAIA, content_tags={outlier: SERRA})

    items = {photo["item_id"]: photo for photo in review.photos(key)["items"]}

    assert items[plain]["content_tag"] is None
    assert items[plain]["tags"] == [PRAIA]
    assert items[outlier]["content_tag"] == SERRA
    assert items[outlier]["tags"] == [PRAIA, SERRA]


# --- as ações sobre as fotos -------------------------------------------------------------------


def test_approving_keeps_the_suggested_tags(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA, SERRA])

    result = review.act("approve", review.ids(item))

    assert result == {"changed": 1, "skipped": 0}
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
    key = review.key(failed)

    review.tags("add", review.ids(failed), [PRAIA])
    assert review.states(key) == {"b.jpg": "edited"}
    review.act("approve", review.ids(failed))

    assert [a.tags for a in review.outcome().approved] == [(PRAIA,)]


def test_replace_add_and_remove_tags(review: Review) -> None:
    item = review.photo("a.jpg", status=None)
    other = review.photo("b.jpg", status=None)
    key = review.answer_group([item, other], tag=PRAIA, content_tags={other: SERRA})
    both = review.ids(item, other)

    def current() -> dict[int, list[str]]:
        return {p["item_id"]: p["tags"] for p in review.photos(key)["items"]}

    review.tags("add", both, [NATAL])
    after_add = current()
    review.tags("remove", both, [PRAIA])
    after_remove = current()
    review.tags("replace", review.ids(item), [SERRA, NATAL])
    after_replace = current()

    assert after_add == {item: [PRAIA, NATAL], other: [PRAIA, SERRA, NATAL]}
    assert after_remove == {item: [NATAL], other: [SERRA, NATAL]}
    assert after_replace == {item: [SERRA, NATAL], other: [SERRA, NATAL]}
    assert set(review.states(key).values()) == {"edited"}


def test_a_change_that_leaves_the_tags_alone_does_not_touch_the_photo(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])
    key = review.key(item)
    review.act("approve", review.ids(item))

    result = review.tags("add", review.ids(item), [PRAIA])

    assert result["changed"] == 0
    assert review.states(key, "approved") == {"a.jpg": "approved"}


def test_editing_an_approved_photo_sends_it_back_to_edited(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])
    review.act("approve", review.ids(item))

    review.tags("add", review.ids(item), [SERRA])

    assert review.states(review.key(item)) == {"a.jpg": "edited"}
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
    assert review.states(review.key(item)) == {"a.jpg": "to_review"}


def test_removing_a_tag_outside_the_digikam_tree_works(review: Review) -> None:
    # A tag que a foto já leva vale mesmo sem estar na árvore (a tag nova ainda não criada).
    item = review.photo("a.jpg", tags=["Evento/Nova"])

    result = review.tags("remove", review.ids(item), ["Evento/Nova"])

    assert result["changed"] == 1
    assert review.photos(review.key(item))["items"][0]["tags"] == []


def drafts(result: dict[str, Any]) -> dict[int, tuple[list[str], str]]:
    return {d["item_id"]: (d["tags"], d["state"]) for d in result["previous"]}


def test_a_tag_action_returns_the_draft_of_each_photo_it_changed(review: Review) -> None:
    plain = review.photo("a.jpg", tags=[PRAIA])
    edited = review.photo("b.jpg", tags=[PRAIA])
    approved = review.photo("c.jpg", tags=[PRAIA])
    untouched = review.photo("d.jpg", tags=[SERRA])
    review.tags("add", review.ids(edited), [NATAL])
    review.act("approve", review.ids(approved))

    result = review.tags("replace", review.ids(plain, edited, approved, untouched), [SERRA])

    assert drafts(result) == {
        plain: ([PRAIA], "to_review"),
        edited: ([PRAIA, NATAL], "edited"),
        approved: ([PRAIA], "approved"),
    }
    assert result["changed"] == 3


def test_restore_puts_each_photo_back_to_its_draft_and_state(review: Review) -> None:
    plain = review.photo("a.jpg", tags=[PRAIA])
    edited = review.photo("b.jpg", tags=[PRAIA])
    review.tags("add", review.ids(edited), [NATAL])
    changed = review.tags("replace", review.ids(plain, edited), [SERRA])

    result = restore(review, changed)

    assert result == {"changed": 2, "skipped": 0}
    after = {
        p["item_id"]: (p["tags"], p["state"]) for p in review.photos(review.key(plain))["items"]
    }
    assert after[plain] == ([PRAIA], "to_review")
    after = {
        p["item_id"]: (p["tags"], p["state"]) for p in review.photos(review.key(edited))["items"]
    }
    assert after[edited] == ([PRAIA, NATAL], "edited")
    with review.database.session() as session:
        assert [row.item_id for row in session.scalars(select(PhotoReview))] == [edited]


def test_restore_leaves_a_photo_decided_in_the_meantime_alone(review: Review) -> None:
    kept = review.photo("a.jpg", tags=[PRAIA])
    approved = review.photo("b.jpg", tags=[PRAIA])
    rejected = review.photo("c.jpg", tags=[PRAIA])
    changed = review.tags("replace", review.ids(kept, approved, rejected), [SERRA])
    review.act("approve", review.ids(approved))
    review.act("reject", review.ids(rejected))

    result = restore(review, changed)

    assert result == {"changed": 1, "skipped": 2}
    tags = {
        photo["item_id"]: (photo["tags"], photo["state"])
        for state in ("pending", "approved", "rejected")
        for photo in [
            *review.photos(review.key(kept), state)["items"],
            *review.photos(review.key(approved), state)["items"],
            *review.photos(review.key(rejected), state)["items"],
        ]
    }
    assert tags[kept] == ([PRAIA], "to_review")
    assert tags[approved] == ([SERRA], "approved")
    assert tags[rejected] == ([SERRA], "rejected")


def restore(review: Review, changed: dict[str, Any]) -> dict[str, Any]:
    response = review.post("/tags/restore", {"previous": changed["previous"]})
    assert response.status_code == 200, response.text
    return response.json()


def present(review: Review, target: dict[str, Any]) -> list[tuple[str, int]]:
    result = review.post("/tags/present", {"target": target})
    assert result.status_code == 200, result.text
    return [(tag["path"], tag["count"]) for tag in result.json()]


def test_present_tags_count_the_photos_that_carry_each_one(review: Review) -> None:
    first = review.photo("a.jpg", tags=[PRAIA])
    second = review.photo("b.jpg", tags=[PRAIA, SERRA])
    bare = review.photo("c.jpg", tags=[])
    review.tags("add", review.ids(bare), [NATAL])

    assert present(review, review.ids(first, second, bare)) == [(NATAL, 1), (PRAIA, 2), (SERRA, 1)]
    assert present(review, review.ids(first)) == [(PRAIA, 1)]


def test_present_tags_of_the_whole_group_reach_the_pages_not_loaded(review: Review) -> None:
    items = [review.photo(f"f{index:02d}.jpg", status=None) for index in range(70)]
    key = review.answer_group(items, tag=PRAIA)
    review.tags("add", review.ids(*items[65:]), [SERRA])

    assert review.photos(key, limit=10)["total"] == 70
    assert present(review, {"group": key}) == [(PRAIA, 70), (SERRA, 5)]


def test_present_tags_ignore_the_rejected_photos(review: Review) -> None:
    kept = review.photo("a.jpg", tags=[PRAIA])
    rejected = review.photo("b.jpg", tags=[SERRA])
    review.act("reject", review.ids(rejected))

    assert present(review, review.ids(kept, rejected)) == [(PRAIA, 1)]


def test_reject_and_revert(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])
    key = review.key(item)

    review.act("reject", review.ids(item))
    assert review.states(key, "rejected") == {"a.jpg": "rejected"}
    assert review.outcome().rejected == [item]

    result = review.act("revert", review.ids(item))
    assert result["changed"] == 1
    assert review.states(key) == {"a.jpg": "to_review"}
    assert review.outcome().rejected == []


def test_revert_drops_the_edited_tags(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])
    review.tags("replace", review.ids(item), [SERRA])

    review.act("revert", review.ids(item))

    photo = review.photos(review.key(item))["items"][0]
    assert photo["tags"] == [PRAIA]
    with review.database.session() as session:
        assert session.scalars(select(PhotoReview)).all() == []


def test_a_rejected_photo_ignores_approval_and_tag_changes(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])
    review.act("reject", review.ids(item))

    approved = review.act("approve", review.ids(item))
    changed = review.tags("add", review.ids(item), [SERRA])

    assert approved == {"changed": 0, "skipped": 1}
    assert changed == {"changed": 0, "skipped": 1, "previous": []}
    assert review.states(review.key(item), "rejected") == {"a.jpg": "rejected"}


def test_approving_the_group_uses_the_edited_tags_and_leaves_rejected_alone(
    review: Review,
) -> None:
    plain = review.photo("a.jpg", status=None)
    edited = review.photo("b.jpg", status=None)
    rejected = review.photo("c.jpg", status=None)
    key = review.answer_group([plain, edited, rejected], tag=PRAIA)
    review.tags("replace", review.ids(edited), [SERRA])
    review.act("reject", review.ids(rejected))

    result = review.act("approve", {"group": key})

    assert result == {"changed": 2, "skipped": 0}
    outcome = review.outcome()
    assert sorted((a.item_id, a.tags) for a in outcome.approved) == [
        (plain, (PRAIA,)),
        (edited, (SERRA,)),
    ]
    assert outcome.rejected == [rejected]


def test_a_whole_group_selection_reaches_the_photos_of_other_pages(review: Review) -> None:
    items = [review.photo(f"f{index:02d}.jpg", status=None) for index in range(70)]
    key = review.answer_group(items, tag=PRAIA)

    result = review.tags("add", {"group": key}, [SERRA])

    assert result["changed"] == 70
    assert review.photos(key, limit=1)["total"] == 70


def test_the_action_needs_exactly_one_scope(review: Review) -> None:
    both = review.post("/approve", {"target": {"group": "group:1", "item_ids": [1]}})
    neither = review.post("/approve", {"target": {}})

    assert both.status_code == 422
    assert neither.status_code == 422


# --- a tag nova do grupo -----------------------------------------------------------------------


def new_group(review: Review, count: int = 2, **extra: Any) -> tuple[str, list[int]]:
    """Um grupo em que o modelo propõe uma tag nova no ramo `Evento`."""
    items = [review.photo(f"n{index}.jpg", status=None) for index in range(count)]
    key = review.answer_group(items, outcome="new", new_tag=("Evento", "Páscoa"), tag=None, **extra)
    return key, items


def test_approving_a_new_tag_group_writes_the_branch_and_the_name(review: Review) -> None:
    key, items = new_group(review)

    result = review.act("approve", {"group": key}, new_tag_name="Formatura")

    assert result == {"changed": 2, "skipped": 0}
    assert [(a.item_id, a.tags) for a in review.outcome().approved] == [
        (items[0], ("Evento/Formatura",)),
        (items[1], ("Evento/Formatura",)),
    ]


def test_a_new_tag_group_adds_the_new_tag_after_the_content_tag(review: Review) -> None:
    plain = review.photo("a.jpg", status=None)
    outlier = review.photo("b.jpg", status=None)
    key = review.answer_group(
        [plain, outlier],
        outcome="new",
        tag=None,
        new_tag=("Evento", "Páscoa"),
        content_tags={outlier: PRAIA},
    )

    review.act("approve", {"group": key}, new_tag_name="  Páscoa ")

    assert {a.item_id: a.tags for a in review.outcome().approved} == {
        plain: ("Evento/Páscoa",),
        outlier: (PRAIA, "Evento/Páscoa"),
    }


@pytest.mark.parametrize("name", [None, "", "   ", "Dia/Noite", "x" * 61])
def test_a_new_tag_group_needs_a_valid_name(review: Review, name: str | None) -> None:
    key, _ = new_group(review)

    response = review.post("/approve", {"target": {"group": key}, "new_tag_name": name})

    assert response.status_code == 400
    assert review.outcome().approved == []
    assert review.states(key) == {"n0.jpg": "to_review", "n1.jpg": "to_review"}


def test_a_name_of_60_characters_is_valid(review: Review) -> None:
    key, _ = new_group(review, count=1)

    response = review.post("/approve", {"target": {"group": key}, "new_tag_name": "x" * 60})

    assert response.status_code == 200
    assert [a.tags for a in review.outcome().approved] == [(f"Evento/{'x' * 60}",)]


def test_approving_selected_photos_of_a_new_tag_group_needs_the_name_too(review: Review) -> None:
    _, items = new_group(review)

    refused = review.post("/approve", {"target": {"item_ids": [items[0]]}})
    accepted = review.post(
        "/approve", {"target": {"item_ids": [items[0]]}, "new_tag_name": "Formatura"}
    )

    assert refused.status_code == 400
    assert accepted.status_code == 200
    assert [(a.item_id, a.tags) for a in review.outcome().approved] == [
        (items[0], ("Evento/Formatura",))
    ]


def test_an_edited_photo_of_a_new_tag_group_keeps_its_own_tags(review: Review) -> None:
    key, items = new_group(review)
    review.tags("replace", review.ids(items[0]), [PRAIA])

    review.act("approve", {"group": key}, new_tag_name="Formatura")

    assert {a.item_id: a.tags for a in review.outcome().approved} == {
        items[0]: (PRAIA,),
        items[1]: ("Evento/Formatura",),
    }


def test_the_name_is_not_needed_when_no_photo_takes_the_new_tag(review: Review) -> None:
    key, items = new_group(review, count=1)
    review.tags("replace", review.ids(items[0]), [PRAIA])

    response = review.post("/approve", {"target": {"group": key}})

    assert response.status_code == 200


def test_a_name_sent_for_a_tag_group_is_ignored(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])

    review.act("approve", review.ids(item), new_tag_name="Formatura")

    assert [a.tags for a in review.outcome().approved] == [(PRAIA,)]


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

    key = review.answer(item, status, tags, reason="falhou" if status == "failure" else None)

    assert review.outcome().approved == []
    photo = review.photos(key)["items"][0]
    assert photo["state"] == "to_review"
    assert photo["tags"] == tags


def test_a_group_that_turns_into_a_new_tag_goes_back_to_review(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])
    review.act("approve", review.ids(item))

    key = review.answer_group([item], outcome="new", tag=None, new_tag=("Evento", "Páscoa"))

    assert review.outcome().approved == []
    assert review.states(key) == {"a.jpg": "to_review"}


def test_a_new_content_tag_sends_the_photo_back_to_review(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])
    review.act("approve", review.ids(item))

    review.answer_group([item], tag=PRAIA, content_tags={item: SERRA})

    assert review.outcome().approved == []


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
    key = review.answer(item, "suggestion", [PRAIA])
    assert review.states(key) == {"a.jpg": "to_review"}


def test_a_stale_row_is_replaced_when_the_photo_is_reviewed_again(review: Review) -> None:
    item = review.photo("a.jpg", tags=[PRAIA])
    review.act("approve", review.ids(item))
    review.answer(item, "suggestion", [SERRA])

    review.act("approve", review.ids(item))

    with review.database.session() as session:
        rows = session.scalars(select(PhotoReview)).all()
        assert [(row.state, row.answer_tags) for row in rows] == [("approved", [SERRA])]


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
        "attention_groups": 0,
    }


def test_a_group_spans_the_time_of_its_photos(review: Review) -> None:
    first = review.photo("a.jpg", status=None, taken_at=DAY_ONE)
    last = review.photo("b.jpg", status=None, taken_at=DAY_ONE + timedelta(hours=2))
    key = review.answer_group([first, last])

    group = review.group(key)

    assert group["starts_at"] == DAY_ONE.isoformat()
    assert group["ends_at"] == (DAY_ONE + timedelta(hours=2)).isoformat()


def test_a_video_shows_its_kind_and_duration_next_to_the_photos(review: Review) -> None:
    photo = review.photo("foto.jpg", taken_at=datetime(2024, 12, 25, 10, 0))
    video = review.inbox.add(
        review.database,
        "filme.mp4",
        kind="video",
        duration=2,
        taken_at=datetime(2024, 12, 25, 10, 5),
    )
    key = review.answer_group([photo, video])

    listed = {Path(p["relative_path"]).name: p for p in review.photos(key)["items"]}

    assert (listed["foto.jpg"]["kind"], listed["foto.jpg"]["duration_seconds"]) == ("photo", None)
    assert (listed["filme.mp4"]["kind"], listed["filme.mp4"]["duration_seconds"]) == ("video", 2)


# --- o complemento e as alternativas --------------------------------------------------------


def complement_group(review: Review) -> tuple[str, list[int]]:
    items = [review.photo(f"f{n}.jpg", status=None) for n in range(2)]
    key = review.answer_group(
        items,
        tag=NATAL,
        kind="needs_complement",
        missing="de quem é o aniversário",
        guesses=["Ana", "Bia"],
        attention="Falta um complemento",
    )
    return key, items


def test_a_group_that_needs_a_complement_shows_what_is_missing_and_the_guesses(
    review: Review,
) -> None:
    key, _ = complement_group(review)

    group = review.group(key)

    assert (group["kind"], group["missing"], group["guesses"]) == (
        "needs_complement",
        "de quem é o aniversário",
        ["Ana", "Bia"],
    )
    assert group["attention"] == "Falta um complemento"


def test_approving_a_complement_group_with_a_name_swaps_the_type_for_the_child_tag(
    review: Review,
) -> None:
    key, items = complement_group(review)

    result = review.act("approve", {"group": key}, new_tag_name=" Ana ")

    assert result == {"changed": 2, "skipped": 0}
    assert [(a.item_id, a.tags) for a in review.outcome().approved] == [
        (items[0], ("Evento/Natal/Ana",)),
        (items[1], ("Evento/Natal/Ana",)),
    ]


def test_approving_a_complement_group_without_a_name_keeps_the_type(review: Review) -> None:
    key, _ = complement_group(review)

    review.act("approve", {"group": key})

    assert [a.tags for a in review.outcome().approved] == [(NATAL,), (NATAL,)]


def test_a_complement_name_with_a_slash_is_a_400(review: Review) -> None:
    key, _ = complement_group(review)

    response = review.post("/approve", {"target": {"group": key}, "new_tag_name": "a/b"})

    assert response.status_code == 400


def alternatives_group(review: Review) -> tuple[str, list[int]]:
    items = [review.photo(f"f{n}.jpg", status=None) for n in range(2)]
    key = review.answer_group(items, tag=PRAIA, alternatives=[SERRA, NATAL])
    return key, items


def test_picking_an_alternative_swaps_the_group_tag_and_keeps_the_other_tags(
    review: Review,
) -> None:
    first, second = (review.photo(f"f{n}.jpg", status=None) for n in range(2))
    key = review.answer_group(
        [first, second], tag=PRAIA, content_tags={second: NATAL}, alternatives=[SERRA]
    )

    result = review.act("group-tag", {"group": key}, tag=SERRA)

    assert result["changed"] == 2
    photos = {p["item_id"]: (p["tags"], p["state"]) for p in review.photos(key)["items"]}
    assert photos == {first: ([SERRA], "edited"), second: ([SERRA, NATAL], "edited")}


def test_the_swap_can_be_undone_with_the_restore_of_the_tags(review: Review) -> None:
    key, items = alternatives_group(review)
    changed = review.act("group-tag", {"group": key}, tag=SERRA)

    result = restore(review, changed)

    assert result == {"changed": 2, "skipped": 0}
    assert {p["item_id"]: (p["tags"], p["state"]) for p in review.photos(key)["items"]} == {
        items[0]: ([PRAIA], "to_review"),
        items[1]: ([PRAIA], "to_review"),
    }


def test_after_a_swap_another_alternative_replaces_the_one_already_taken(review: Review) -> None:
    key, items = alternatives_group(review)
    review.act("group-tag", {"group": key}, tag=SERRA)

    review.act("group-tag", {"group": key}, tag=NATAL)

    assert {p["item_id"]: p["tags"] for p in review.photos(key)["items"]} == {
        items[0]: [NATAL],
        items[1]: [NATAL],
    }


def test_the_swap_leaves_a_rejected_photo_alone(review: Review) -> None:
    _, items = alternatives_group(review)
    review.act("reject", review.ids(items[1]))

    result = review.act("group-tag", review.ids(*items), tag=SERRA)

    assert (result["changed"], result["skipped"]) == (1, 1)


def test_an_alternative_outside_the_digikam_tree_is_a_400(review: Review) -> None:
    key, _ = alternatives_group(review)

    response = review.post("/group-tag", {"target": {"group": key}, "tag": "Lugar/Nao/Existe"})

    assert response.status_code == 400


# --- as tags sugeridas -------------------------------------------------------------------------

MEMES = "Conteúdo/Memes"
SUGGESTED = "/api/review/suggested-tags"
ASKED = itertools.count()


def ask_for(review: Review, name: str, count: int = 1, **extra: Any) -> tuple[str, list[int]]:
    """Um grupo respondido pelo modelo cuja tag ideal é `name`."""
    batch = next(ASKED)
    items = [review.photo(f"ask{batch}-{index}.jpg", status=None) for index in range(count)]
    extra.setdefault("tag", PRAIA)
    return review.answer_group(items, ideal_tag=name, **extra), items


def suggested(review: Review) -> dict[str, Any]:
    response = review.client.get(SUGGESTED)
    assert response.status_code == 200, response.text
    return response.json()


def decide(review: Review, key: str, decision: str, new_name: str | None = None) -> Any:
    return review.post(
        "/suggested-tags/decide", {"key": key, "decision": decision, "new_name": new_name}
    )


def test_an_ideal_tag_asked_by_two_groups_goes_to_the_top_list(review: Review) -> None:
    ask_for(review, MEMES, 2)
    ask_for(review, "conteudo/memes", 1)

    result = suggested(review)

    assert result["single"] == []
    [item] = result["shared"]
    assert (item["key"], item["name"], item["groups"], item["media"]) == (
        "conteudo/memes",
        MEMES,
        2,
        3,
    )


def test_an_ideal_tag_asked_by_one_group_goes_to_its_card(review: Review) -> None:
    ask_for(review, MEMES)

    result = suggested(review)

    assert result["shared"] == []
    [item] = result["single"]
    assert (item["groups"], item["media"]) == (1, 1)
    assert len(item["group_ids"]) == 1


def test_an_ideal_tag_the_digikam_has_is_not_suggested(review: Review) -> None:
    ask_for(review, "lugar/serra", 2)
    ask_for(review, SERRA, 1)

    assert suggested(review) == {"shared": [], "single": []}


def test_the_similar_photos_level_does_not_ask_for_an_ideal_tag(review: Review) -> None:
    items = [review.photo(f"l{index}.jpg", status=None) for index in range(2)]
    review.answer_group(items, ideal_tag=MEMES, level=0)

    assert suggested(review) == {"shared": [], "single": []}


def test_a_new_tag_group_is_listed_only_on_the_top_list(review: Review) -> None:
    items = [review.photo("n.jpg", status=None)]
    review.answer_group(
        items, outcome="new", tag=None, new_tag=("Conteúdo", "Memes"), ideal_tag=MEMES
    )

    assert suggested(review) == {"shared": [], "single": []}

    ask_for(review, MEMES)
    [item] = suggested(review)["shared"]
    assert item["groups"] == 2


def test_creating_the_suggested_tag_adds_it_to_every_group_and_approves(review: Review) -> None:
    first_key, first = ask_for(review, MEMES, 2)
    _, second = ask_for(review, MEMES, 1, tag=SERRA)

    key = suggested(review)["shared"][0]["key"]
    response = decide(review, key, "create")

    assert response.status_code == 200, response.text
    assert response.json() == {"changed": 3, "skipped": 0}
    assert {a.item_id: a.tags for a in review.outcome().approved} == {
        first[0]: (PRAIA, MEMES),
        first[1]: (PRAIA, MEMES),
        second[0]: (SERRA, MEMES),
    }
    assert review.group(first_key, "approved")["approved"] == 2
    assert suggested(review) == {"shared": [], "single": []}


def test_renaming_the_suggested_tag_adds_the_new_path(review: Review) -> None:
    _, items = ask_for(review, MEMES, 1)
    ask_for(review, MEMES, 1)

    response = decide(review, "conteudo/memes", "rename", "  Conteúdo / Humor ")

    assert response.status_code == 200, response.text
    assert {a.item_id: a.tags for a in review.outcome().approved}[items[0]] == (
        PRAIA,
        "Conteúdo/Humor",
    )


@pytest.mark.parametrize("name", [None, "", "Humor", "Conteúdo/" + "x" * 61])
def test_renaming_needs_a_valid_path(review: Review, name: str | None) -> None:
    ask_for(review, MEMES, 1)
    ask_for(review, MEMES, 1)

    response = decide(review, "conteudo/memes", "rename", name)

    assert response.status_code == 400
    assert review.outcome().approved == []


def test_renaming_to_a_tag_the_digikam_has_uses_its_path(review: Review) -> None:
    _, items = ask_for(review, MEMES, 1)

    decide(review, "conteudo/memes", "rename", "lugar/SERRA")

    assert {a.item_id: a.tags for a in review.outcome().approved}[items[0]] == (PRAIA, SERRA)


def test_refusing_hides_the_suggestion_for_good_and_keeps_the_model_choice(review: Review) -> None:
    key, _ = ask_for(review, MEMES, 2)

    response = decide(review, "conteudo/memes", "refuse")

    assert response.status_code == 200, response.text
    assert suggested(review) == {"shared": [], "single": []}
    ask_for(review, "CONTEÚDO/memes", 1)
    assert suggested(review) == {"shared": [], "single": []}
    assert review.group(key)["tag"] == PRAIA
    assert review.outcome().approved == []


def test_refusing_a_new_tag_group_leaves_it_without_a_tag(review: Review) -> None:
    items = [review.photo(f"r{index}.jpg", status=None) for index in range(2)]
    key = review.answer_group(
        items, outcome="new", tag=None, new_tag=("Conteúdo", "Memes"), ideal_tag=MEMES
    )
    ask_for(review, MEMES)

    decide(review, "conteudo/memes", "refuse")

    group = review.group(key)
    assert group["outcome"] == "none_of_these"
    assert group["new_tag"] is None
    review.act("approve", {"group": key})
    assert {a.tags for a in review.outcome().approved} == {()}


def test_deciding_on_a_suggestion_that_is_gone_is_a_400(review: Review) -> None:
    response = decide(review, "conteudo/memes", "create")

    assert response.status_code == 400
