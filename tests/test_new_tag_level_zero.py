"""A tag nova aprovada vale para os grupos dela: o nível 0 é refeito nos grupos ainda não revisados
quando a Revisão aprova uma tag que o digiKam não tem, e o que a retirada da aprovação sustentava
sai."""

from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.classification.models import ClassificationGroup, GroupMember
from backend.inventory.models import InventoryItem
from backend.jobs import Job
from backend.similarity.learning import ItemEmbedding, save_item_vectors
from backend.similarity.models import PhotoVector
from backend.state import StateDatabase
from helpers import FakeEmbedder
from test_review import MEMES, PRAIA, SERRA, Review, make_inbox

# Os vetores de três cenas sem nada em comum: o voto de uma não vê as fotos das outras.
MEMES_SCENE = (1.0, 0.0, 0.0)
BEACH_SCENE = (0.0, 1.0, 0.0)
OTHER_SCENE = (0.0, 0.0, 1.0)
BEACH_PHOTOS = 4


@pytest.fixture
def review(client: TestClient, app_dirs: Path) -> Review:
    return Review(client, make_inbox(app_dirs))


def keep_scene(review: Review, item_id: int, scene: tuple[float, float, float]) -> None:
    """Guarda como vetor da mídia a cena dada."""
    with review.database.session() as session:
        item = session.get(InventoryItem, item_id)
        assert item is not None
        save_item_vectors(
            session,
            FakeEmbedder.model_name,
            [ItemEmbedding(item.id, item.size, item.mtime_ns, np.array(scene, dtype=np.float32))],
        )
        session.commit()


def seed_beach_library(review: Review) -> None:
    """Fotos da Biblioteca com Lugar/Praia, todas da cena da praia."""
    with review.database.session() as session:
        for number in range(BEACH_PHOTOS):
            session.add(
                PhotoVector(
                    path=f"biblioteca/praia-{number}.jpg",
                    size=1,
                    mtime_ns=1,
                    model=FakeEmbedder.model_name,
                    vector=np.array(BEACH_SCENE, dtype=np.float32).tobytes(),
                    tags=[PRAIA],
                    origin="library",
                )
            )
        session.commit()


def new_tag_photo(review: Review, name: str = "memes.jpg") -> int:
    """Uma foto da cena dos memes num grupo em que o modelo propõe a tag nova `Conteúdo/Memes`."""
    item = review.photo(name, status=None)
    keep_scene(review, item, MEMES_SCENE)
    review.answer_group([item], outcome="new", tag=None, new_tag=("Conteúdo", "Memes"), level=1)
    return item


def waiting_photo(
    review: Review,
    name: str,
    scene: tuple[float, float, float] = MEMES_SCENE,
    *,
    tag: str | None = PRAIA,
    level: int | None = 1,
    answered: bool = True,
) -> int:
    """Uma foto de `scene` num grupo respondido com a tag `tag` (sem tag, sem resposta)."""
    item = review.photo(name, status=None)
    keep_scene(review, item, scene)
    review.answer_group(
        [item],
        outcome="tag" if tag else None,
        tag=tag,
        level=level if tag else None,
        answered=answered and tag is not None,
    )
    return item


def approve_new_tag(review: Review, item: int) -> None:
    review.approve(review.ids(item), new_tag_name="Memes")
    review.client.app.state.jobs.wait(10)  # type: ignore[attr-defined]


def group_of(database: StateDatabase, item_id: int) -> ClassificationGroup:
    with database.session() as session:
        group = session.scalars(
            select(ClassificationGroup)
            .join(GroupMember, GroupMember.group_id == ClassificationGroup.id)
            .where(GroupMember.item_id == item_id)
        ).one()
        session.expunge(group)
        return group


def suggested_of(database: StateDatabase, item_id: int) -> list[str]:
    with database.session() as session:
        return list(
            session.scalars(
                select(GroupMember.suggested_tags).where(GroupMember.item_id == item_id)
            ).one()
        )


def jobs_of(database: StateDatabase) -> list[Job]:
    with database.session() as session:
        return list(session.scalars(select(Job).where(Job.kind == "level_zero_tag")))


def added_tags_of(database: StateDatabase, item_id: int) -> list[dict[str, str]]:
    return group_of(database, item_id).added_tags or []


# --- a tag nova aprovada refaz o nível 0 -------------------------------------------------------


def test_approving_a_new_tag_hands_the_level_zero_job_to_the_queue(review: Review) -> None:
    seed_beach_library(review)
    approved = new_tag_photo(review)

    approve_new_tag(review, approved)

    (job,) = jobs_of(review.database)
    assert job.status == "done"


def test_approving_a_group_without_a_new_tag_hands_nothing_to_the_queue(review: Review) -> None:
    seed_beach_library(review)
    item = waiting_photo(review, "a.jpg")

    review.approve(review.ids(item))
    review.client.app.state.jobs.wait(10)  # type: ignore[attr-defined]

    assert jobs_of(review.database) == []


def test_the_new_tag_joins_the_answered_group_where_the_similar_photos_pick_it(
    review: Review,
) -> None:
    seed_beach_library(review)
    approved = new_tag_photo(review)
    answered = waiting_photo(review, "b.jpg")

    approve_new_tag(review, approved)

    # A tag do modelo fica, a nova entra depois dela, com o motivo do voto.
    assert suggested_of(review.database, answered) == [PRAIA, MEMES]
    group = group_of(review.database, answered)
    assert group.outcome == "tag"
    assert group.tag == PRAIA
    assert group.level == 1
    assert group.added_tags == [
        {"tag": MEMES, "reason": f"1 das 1 fotos mais parecidas têm {MEMES}"}
    ]
    [shown] = [item for item in review.groups() if item["id"] == group.id]
    assert shown["added_tags"] == group.added_tags


def test_the_group_with_a_decision_that_still_holds_stays_out(review: Review) -> None:
    seed_beach_library(review)
    approved = new_tag_photo(review)
    decided = waiting_photo(review, "decidida.jpg")
    edited = waiting_photo(review, "editada.jpg")
    review.approve(review.ids(decided))
    review.edit(review.ids(edited), [SERRA])

    approve_new_tag(review, approved)

    for item in (decided, edited):
        assert suggested_of(review.database, item) == [PRAIA]
        assert added_tags_of(review.database, item) == []
    assert review.states(review.key(edited)) == {"editada.jpg": "edited"}


def test_a_group_the_model_never_answered_becomes_a_level_zero_group_with_the_new_tag(
    review: Review,
) -> None:
    seed_beach_library(review)
    approved = new_tag_photo(review)
    waiting = waiting_photo(review, "espera.jpg", tag=None)

    approve_new_tag(review, approved)

    group = group_of(review.database, waiting)
    assert (group.level, group.outcome, group.tag, group.kind) == (0, "tag", MEMES, "existing")
    assert group.answered_at is not None
    assert suggested_of(review.database, waiting) == [MEMES]
    assert [entry["tag"] for entry in group.added_tags or []] == [MEMES]
    assert [candidate["tag"] for candidate in group.candidates or []] == [MEMES]


def test_a_group_where_the_new_tag_does_not_lead_stays_as_it_was(review: Review) -> None:
    seed_beach_library(review)
    approved = new_tag_photo(review)
    beach = waiting_photo(review, "praia.jpg", BEACH_SCENE)
    unknown = waiting_photo(review, "outra.jpg", OTHER_SCENE)
    by_similar = waiting_photo(review, "parecida.jpg", level=0)

    approve_new_tag(review, approved)

    for item in (beach, unknown, by_similar):
        assert suggested_of(review.database, item) == [PRAIA]
        assert added_tags_of(review.database, item) == []


def test_the_notice_counts_the_groups_the_new_tag_entered(review: Review) -> None:
    seed_beach_library(review)
    approved = new_tag_photo(review)
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        waiting_photo(review, name)
    waiting_photo(review, "praia.jpg", BEACH_SCENE)

    approve_new_tag(review, approved)

    (job,) = jobs_of(review.database)
    assert job.notice == f"{MEMES} entrou em 3 grupos pelas fotos parecidas"
    assert (job.done, job.total) == (4, 4)


def test_the_notice_says_when_no_group_changed(review: Review) -> None:
    seed_beach_library(review)
    approved = new_tag_photo(review)
    waiting_photo(review, "praia.jpg", BEACH_SCENE)

    approve_new_tag(review, approved)

    (job,) = jobs_of(review.database)
    assert job.notice == "Nenhum grupo mudou."


def test_deciding_a_suggested_tag_the_digikam_lacks_hands_the_job_to_the_queue(
    review: Review,
) -> None:
    seed_beach_library(review)
    asked = review.photo("pedida.jpg", status=None)
    other = review.photo("outra.jpg", status=None)
    for item in (asked, other):
        review.answer_group([item], outcome="none_of_these", tag=None, ideal_tag=MEMES, level=1)
    keep_scene(review, asked, MEMES_SCENE)
    waiting = waiting_photo(review, "espera.jpg")

    response = review.post(
        "/suggested-tags/decide", {"key": "conteudo/memes", "decision": "create", "new_name": None}
    )
    review.client.app.state.jobs.wait(10)  # type: ignore[attr-defined]

    assert response.status_code == 200, response.text
    assert response.json() == {"changed": 2, "skipped": 0}
    assert len(jobs_of(review.database)) == 1
    assert suggested_of(review.database, waiting) == [PRAIA, MEMES]


def test_deciding_a_suggested_tag_the_digikam_has_hands_nothing_to_the_queue(
    review: Review,
) -> None:
    seed_beach_library(review)
    for name in ("a.jpg", "b.jpg"):
        item = review.photo(name, status=None)
        review.answer_group([item], ideal_tag=MEMES, tag=PRAIA, level=1)

    # O nome novo é uma tag que o digiKam já tem: nada nasce, e o nível 0 não muda.
    response = review.post(
        "/suggested-tags/decide",
        {"key": "conteudo/memes", "decision": "rename", "new_name": "lugar/SERRA"},
    )
    review.client.app.state.jobs.wait(10)  # type: ignore[attr-defined]

    assert response.status_code == 200, response.text
    assert jobs_of(review.database) == []


def test_the_job_changes_nothing_when_the_index_is_empty(review: Review) -> None:
    approved = review.photo("memes.jpg", status=None)
    review.answer_group([approved], outcome="new", tag=None, new_tag=("Conteúdo", "Memes"), level=1)
    waiting = waiting_photo(review, "espera.jpg")
    unanswered = waiting_photo(review, "sem-resposta.jpg", tag=None)

    # A foto aprovada sem vetor não entra no índice: o nível 0 não tem com quem votar.
    approve_new_tag(review, approved)

    (job,) = jobs_of(review.database)
    assert job.notice is not None
    assert job.notice.startswith("Nenhum grupo mudou")
    assert suggested_of(review.database, waiting) == [PRAIA]
    assert group_of(review.database, unanswered).level is None


# --- desfazer a aprovação ----------------------------------------------------------------------


def test_reverting_the_approval_takes_the_new_tag_out_of_the_groups_it_no_longer_leads(
    review: Review,
) -> None:
    seed_beach_library(review)
    approved = new_tag_photo(review)
    answered = waiting_photo(review, "b.jpg")
    waiting = waiting_photo(review, "espera.jpg", tag=None)
    approve_new_tag(review, approved)
    assert added_tags_of(review.database, answered) != []

    review.act("revert", review.ids(approved))
    review.client.app.state.jobs.wait(10)  # type: ignore[attr-defined]

    # A sugestão do modelo volta como era, sem a tag nova nem o motivo dela.
    assert suggested_of(review.database, answered) == [PRAIA]
    assert group_of(review.database, answered).added_tags is None
    # O grupo que só virou do nível 0 pela tag nova volta a esperar resposta.
    group = group_of(review.database, waiting)
    assert (group.level, group.outcome, group.tag, group.kind, group.answered_at) == (
        None,
        None,
        None,
        None,
        None,
    )
    assert group.candidates is None
    assert group.added_tags is None
    assert suggested_of(review.database, waiting) == []
    last = jobs_of(review.database)[-1]
    assert last.notice == f"{MEMES} saiu de 2 grupos"


def test_reverting_keeps_the_groups_already_decided(review: Review) -> None:
    seed_beach_library(review)
    approved = new_tag_photo(review)
    decided = waiting_photo(review, "decidido.jpg")
    open_group = waiting_photo(review, "aberto.jpg")
    approve_new_tag(review, approved)
    review.approve(review.ids(decided))

    review.act("revert", review.ids(approved))
    review.client.app.state.jobs.wait(10)  # type: ignore[attr-defined]

    # O grupo aprovado depois da entrada da tag segue com ela; o aberto a perde.
    assert suggested_of(review.database, decided) == [PRAIA, MEMES]
    assert [entry["tag"] for entry in added_tags_of(review.database, decided)] == [MEMES]
    assert suggested_of(review.database, open_group) == [PRAIA]
    assert added_tags_of(review.database, open_group) == []


def test_reverting_a_photo_whose_tag_no_group_received_hands_nothing_to_the_queue(
    review: Review,
) -> None:
    seed_beach_library(review)
    item = waiting_photo(review, "a.jpg", BEACH_SCENE)
    review.approve(review.ids(item))

    review.act("revert", review.ids(item))
    review.client.app.state.jobs.wait(10)  # type: ignore[attr-defined]

    assert jobs_of(review.database) == []


def test_the_added_tags_stay_out_of_the_action_response(review: Review) -> None:
    seed_beach_library(review)
    approved = new_tag_photo(review)

    response: dict[str, Any] = review.approve(review.ids(approved), new_tag_name="Memes")

    assert response == {"changed": 1, "skipped": 0}


@pytest.mark.parametrize("level", [1, 2])
def test_the_groups_of_both_models_keep_their_tag_and_receive_the_new_one(
    review: Review, level: int
) -> None:
    seed_beach_library(review)
    approved = new_tag_photo(review)
    answered = waiting_photo(review, "b.jpg", level=level)

    approve_new_tag(review, approved)

    assert suggested_of(review.database, answered) == [PRAIA, MEMES]
    group = group_of(review.database, answered)
    assert (group.level, group.tag) == (level, PRAIA)
    assert [entry["tag"] for entry in group.added_tags or []] == [MEMES]
