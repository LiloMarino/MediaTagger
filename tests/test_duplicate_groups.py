"""As rotas dos grupos de duplicatas: a lista, a troca de referência, a busca de novo e o que
segue no fluxo comum depois de tirar as cópias."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from backend.classification.models import GroupMember
from backend.classification.service import plan_classification
from backend.config import DEFAULT_PHASH_LIMIT
from backend.inventory.models import (
    DuplicateGroup,
    DuplicateMember,
    DuplicateReference,
    InventoryItem,
    KeptDuplicate,
)
from helpers import ORIGIN, encode, make_video, scene
from test_duplicates import run_entry, state
from test_move_duplicates import (
    RUNS,
    Env,
    hold_executor,
    move_all,
    photo,
    runs,
    undo,
    undo_preview,
    wait,
)


@pytest.fixture
def env(app_dirs: Path) -> Env:
    workspace = Env(app_dirs)
    workspace.configure(digikam=False)
    return workspace


GROUPS = "/api/duplicates/groups"
SEARCH = "/api/duplicates/search"


def groups(client: TestClient, **params: int) -> dict:
    response = client.get(GROUPS, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def names(group: dict) -> list[str]:
    return [os.path.basename(member["path"]) for member in group["members"]]


def item_id_of(client: TestClient, name: str) -> int:
    with state(client).session() as session:
        return next(i.id for i in session.query(InventoryItem) if i.path.endswith(name))


def search(client: TestClient) -> dict:
    response = client.post(SEARCH, headers=ORIGIN)
    assert response.status_code == 200, response.text
    wait(client)
    return response.json()


def test_the_groups_list_each_copy_with_the_similarity_to_the_reference(
    make_client, env: Env
) -> None:
    base = scene(8)
    env.put("a.jpg", encode(base, quality=95))
    env.put("b.jpg", encode(base, quality=95))
    env.put("c.jpg", encode(base.resize((800, 600)), quality=60))
    env.put("outra.jpg", photo(2))
    client = make_client()
    assert groups(client)["searched"] is False
    run_entry(client)

    page = groups(client)

    assert (page["total"], page["searched"], page["library_compared"]) == (1, True, False)
    [group] = page["groups"]
    assert group["reference_locked"] is False
    reference, *copies = group["members"]
    assert (reference["role"], reference["similarity"], reference["match"]) == (
        "reference",
        None,
        None,
    )
    assert reference["item_id"] is not None and reference["size"] > 0
    assert {c["role"] for c in copies} == {"copy"}
    by_name = {os.path.basename(c["path"]): c for c in copies}
    assert (by_name["b.jpg"]["match"], by_name["b.jpg"]["similarity"]) == ("identical", 100)
    assert by_name["c.jpg"]["match"] == "similar"
    assert by_name["c.jpg"]["similarity"] == 97


def test_the_groups_come_in_pages_ordered_by_the_reference_path(make_client, env: Env) -> None:
    for number in range(3):
        content = photo(10 + number)
        env.put(f"g{number}/a.jpg", content)
        env.put(f"g{number}/b.jpg", content)
    client = make_client()
    run_entry(client)

    first = groups(client, offset=0, limit=2)
    second = groups(client, offset=2, limit=2)

    assert (first["total"], len(first["groups"]), len(second["groups"])) == (3, 2, 1)
    references = [g["members"][0]["path"] for g in first["groups"] + second["groups"]]
    assert references == sorted(references)


def test_the_user_can_pick_another_reference_and_the_choice_survives_a_new_search(
    make_client, env: Env
) -> None:
    content = photo(1)
    env.put("a.jpg", content)
    env.put("b.jpg", content)
    client = make_client()
    run_entry(client)
    [group] = groups(client)["groups"]
    other = next(m for m in group["members"] if m["role"] == "copy")

    response = client.post(
        f"{GROUPS}/{group['key']}/reference", json={"item_id": other["item_id"]}, headers=ORIGIN
    )

    assert response.status_code == 204
    [changed] = groups(client)["groups"]
    assert changed["members"][0]["item_id"] == other["item_id"]
    search(client)
    [again] = groups(client)["groups"]
    assert again["members"][0]["item_id"] == other["item_id"]
    with state(client).session() as session:
        assert session.query(DuplicateReference).count() == 1


def test_the_chosen_reference_is_dropped_when_the_group_changes(make_client, env: Env) -> None:
    content = photo(1)
    env.put("a.jpg", content)
    env.put("b.jpg", content)
    client = make_client()
    run_entry(client)
    [group] = groups(client)["groups"]
    other = next(m for m in group["members"] if m["role"] == "copy")
    client.post(
        f"{GROUPS}/{group['key']}/reference", json={"item_id": other["item_id"]}, headers=ORIGIN
    )

    env.put("c.jpg", content)
    run_entry(client)

    [changed] = groups(client)["groups"]
    assert len(changed["members"]) == 3
    assert names(changed)[0] == "a.jpg"
    with state(client).session() as session:
        assert session.query(DuplicateReference).count() == 0


def test_the_reference_swap_is_refused_for_what_the_group_does_not_allow(
    make_client, env: Env
) -> None:
    content = photo(1)
    env.configure()
    env.add_to_library("original.jpg", content)
    env.put("a.jpg", content)
    env.put("b.jpg", content)
    client = make_client()
    run_entry(client)
    [group] = groups(client)["groups"]
    assert group["reference_locked"] is True
    copy = next(m for m in group["members"] if m["role"] == "copy")

    locked = client.post(
        f"{GROUPS}/{group['key']}/reference", json={"item_id": copy["item_id"]}, headers=ORIGIN
    )
    missing = client.post(
        f"{GROUPS}/semgrupo/reference", json={"item_id": copy["item_id"]}, headers=ORIGIN
    )

    assert (locked.status_code, missing.status_code) == (400, 404)


def test_the_reference_swap_waits_for_the_running_job(make_client, env: Env) -> None:
    content = photo(1)
    env.put("a.jpg", content)
    env.put("b.jpg", content)
    client = make_client()
    run_entry(client)
    [group] = groups(client)["groups"]
    other = next(m for m in group["members"] if m["role"] == "copy")
    release = hold_executor(client)

    response = client.post(
        f"{GROUPS}/{group['key']}/reference", json={"item_id": other["item_id"]}, headers=ORIGIN
    )

    release.set()
    wait(client)
    assert response.status_code == 409


def test_the_page_carries_the_range_and_the_finish_time_of_the_last_search(
    make_client, env: Env
) -> None:
    base = scene(8)
    env.put("a.jpg", encode(base, quality=95))
    env.put("b.jpg", encode(base, quality=95))
    client = make_client()
    before = groups(client)
    assert (
        before["searched_phash_limit"],
        before["searched_max_similarity"],
        before["searched_at"],
    ) == (None, None, None)

    run_entry(client)
    first = groups(client)
    # O inventário da entrada busca com a faixa da configuração de então.
    assert (first["searched_phash_limit"], first["searched_max_similarity"]) == (
        DEFAULT_PHASH_LIMIT,
        100,
    )
    assert first["searched_at"] is not None

    env.configure(digikam=False, limit=4, max_similarity=99)
    search(client)

    second = groups(client)
    assert (second["searched_phash_limit"], second["searched_max_similarity"]) == (4, 99)
    assert second["searched_at"] >= first["searched_at"]
    # Mudar a configuração depois da busca não muda a faixa gravada na rodada.
    env.configure(digikam=False, limit=2, max_similarity=100)
    assert groups(client)["searched_phash_limit"] == 4


def test_searching_again_with_a_new_tolerance_changes_the_groups_without_reading_any_media(
    make_client, env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = scene(8)
    env.put("a.jpg", encode(base, quality=95))
    env.put("b.jpg", encode(base.resize((800, 600)), quality=60))
    env.put("outra.jpg", photo(3))
    client = make_client()
    run_entry(client)
    assert groups(client)["total"] == 1
    env.configure(digikam=False, limit=1)
    opened: list[str] = []
    real_open = Image.open

    def spy(fp, *args, **kwargs):
        opened.append(os.fspath(fp) if isinstance(fp, str | Path) else "<stream>")
        return real_open(fp, *args, **kwargs)

    monkeypatch.setattr(Image, "open", spy)

    job = search(client)

    assert job["kind"] == "find_duplicates"
    assert groups(client)["total"] == 0
    media_roots = (str(env.inbox), str(env.library))
    assert not [path for path in opened if path.startswith(media_roots)]

    env.configure(digikam=False)
    search(client)
    assert groups(client)["total"] == 1
    assert not [path for path in opened if path.startswith(media_roots)]


def test_a_search_asked_while_another_job_runs_is_one_queued_task(make_client, env: Env) -> None:
    env.put("a.jpg", photo(1))
    client = make_client()
    run_entry(client)
    release = hold_executor(client)

    first = client.post(SEARCH, headers=ORIGIN).json()
    second = client.post(SEARCH, headers=ORIGIN).json()

    assert (first["status"], first["kind"]) == ("queued", "find_duplicates")
    assert second["queue_id"] == first["queue_id"]
    release.set()
    wait(client)


def _queued_items(session) -> list[int]:
    """Os itens dos grupos que esperam resposta."""
    queued = [group.id for group in plan_classification(session, by_image=False).queue]
    return sorted(
        session.scalars(select(GroupMember.item_id).where(GroupMember.group_id.in_(queued)))
    )


def test_the_unticked_copy_waits_out_of_the_classification_until_it_is_taken_or_kept(
    make_client, env: Env
) -> None:
    content = photo(1)
    env.put("a.jpg", content)
    env.put("b.jpg", content)
    env.put("c.jpg", content)
    client = make_client()
    run_entry(client)
    ids = {name: item_id_of(client, name) for name in ("a.jpg", "b.jpg", "c.jpg")}
    with state(client).session() as session:
        assert _queued_items(session) == [ids["a.jpg"]]

    move_all(client, [ids["c.jpg"]])

    with state(client).session() as session:
        assert _queued_items(session) == [ids["a.jpg"]]
    assert groups(client)["total"] == 1
    assert client.get("/api/inventory/summary").json()["duplicates"]["copies"] == 1


KEEP = "/api/duplicates/keep"
RESTORE = "/api/duplicates/restore"
KEPT = "/api/duplicates/kept"


def keep(client: TestClient, item_ids: list[int]):
    return client.post(KEEP, json={"item_ids": item_ids}, headers=ORIGIN)


def restore(client: TestClient, item_ids: list[int]):
    return client.post(RESTORE, json={"item_ids": item_ids}, headers=ORIGIN)


def kept_names(client: TestClient) -> list[str]:
    response = client.get(KEPT)
    assert response.status_code == 200, response.text
    return [os.path.basename(item["path"]) for item in response.json()["items"]]


def two_identical(make_client, env: Env) -> tuple[TestClient, int]:
    content = photo(1)
    env.put("a.jpg", content)
    env.put("b.jpg", content)
    client = make_client()
    run_entry(client)
    return client, item_id_of(client, "b.jpg")


def test_keeping_the_only_copy_removes_the_group_and_returns_the_media_to_the_ordinary_flow(
    make_client, env: Env
) -> None:
    client, b_id = two_identical(make_client, env)

    assert keep(client, [b_id]).status_code == 204

    assert groups(client)["total"] == 0
    assert kept_names(client) == ["b.jpg"]
    with state(client).session() as session:
        assert _queued_items(session) == sorted([item_id_of(client, "a.jpg"), b_id])


def test_keeping_one_copy_leaves_the_group_with_the_others_and_the_kept_one_protected(
    make_client, env: Env
) -> None:
    content = photo(1)
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        env.put(name, content)
    client = make_client()
    run_entry(client)

    assert keep(client, [item_id_of(client, "b.jpg")]).status_code == 204

    [group] = groups(client)["groups"]
    assert {os.path.basename(m["path"]): m["role"] for m in group["members"]} == {
        "a.jpg": "reference",
        "b.jpg": "protected",
        "c.jpg": "copy",
    }


def test_the_kept_list_comes_from_the_decision_and_never_shows_the_library_media(
    make_client, env: Env
) -> None:
    client, b_id = two_identical(make_client, env)
    with state(client).session() as session:
        group = session.query(DuplicateGroup).one()
        session.add(
            DuplicateMember(
                group_id=group.id,
                item_id=None,
                path=str(env.library / "Evento" / "x.jpg"),
                location="library",
                role="protected",
                kind="exact",
                distance=0,
            )
        )
        session.commit()
    assert kept_names(client) == []

    keep(client, [b_id])

    assert kept_names(client) == ["b.jpg"]
    item = client.get(KEPT).json()["items"][0]
    assert (item["item_id"], item["relative_path"], item["media_kind"]) == (b_id, "b.jpg", "photo")


def test_returning_to_be_a_duplicate_forgets_the_decision_and_the_search_brings_the_group_back(
    make_client, env: Env
) -> None:
    client, b_id = two_identical(make_client, env)
    keep(client, [b_id])
    assert groups(client)["total"] == 0

    response = restore(client, [b_id])

    assert response.status_code == 204
    assert client.get("/api/jobs/current").json() is None
    assert kept_names(client) == []
    with state(client).session() as session:
        assert session.query(KeptDuplicate).count() == 0
    [group] = groups(client)["groups"]
    assert names(group) == ["a.jpg", "b.jpg"]
    assert group["members"][1]["role"] == "copy"


def test_returning_several_kept_copies_in_one_call_brings_all_of_them_back(
    make_client, env: Env
) -> None:
    content = photo(1)
    for name in ("a.jpg", "b.jpg", "c.jpg", "d.jpg"):
        env.put(name, content)
    client = make_client()
    run_entry(client)
    chosen = [item_id_of(client, "b.jpg"), item_id_of(client, "c.jpg")]
    assert keep(client, chosen).status_code == 204
    assert sorted(kept_names(client)) == ["b.jpg", "c.jpg"]

    assert restore(client, chosen).status_code == 204

    assert kept_names(client) == []
    [group] = groups(client)["groups"]
    assert names(group) == ["a.jpg", "b.jpg", "c.jpg", "d.jpg"]
    assert {member["role"] for member in group["members"][1:]} == {"copy"}


def test_keeping_and_returning_are_refused_while_a_job_runs(make_client, env: Env) -> None:
    client, b_id = two_identical(make_client, env)
    keep(client, [b_id])
    release = hold_executor(client)

    assert keep(client, [b_id]).status_code == 409
    assert restore(client, [b_id]).status_code == 409
    assert groups(client)["total"] == 0
    release.set()
    wait(client)
    assert restore(client, [b_id]).status_code == 204
    assert groups(client)["total"] == 1


def test_keep_and_restore_refuse_what_is_not_a_copy_or_not_kept(make_client, env: Env) -> None:
    client, b_id = two_identical(make_client, env)
    a_id = item_id_of(client, "a.jpg")

    assert keep(client, []).status_code == 400
    assert keep(client, [a_id]).status_code == 400
    assert keep(client, [b_id, 987654]).status_code == 400
    assert restore(client, []).status_code == 400
    assert restore(client, [b_id]).status_code == 404
    assert groups(client)["total"] == 1
    assert kept_names(client) == []


def test_the_new_routes_check_origin_and_host(make_client) -> None:
    client = make_client()

    foreign_origin = {"Origin": "http://outro.test"}
    assert client.post(SEARCH, headers=foreign_origin).status_code == 403
    for route in (KEEP, RESTORE):
        assert client.post(route, json={"item_ids": [1]}, headers=foreign_origin).status_code == 403
    reference = f"{GROUPS}/x/reference"
    assert client.post(reference, json={"item_id": 1}, headers=foreign_origin).status_code == 403
    foreign_host = {"Host": "outro.test", **ORIGIN}
    assert client.get(GROUPS, headers=foreign_host).status_code == 403
    assert client.post(SEARCH, headers=foreign_host).status_code == 403
    assert client.get(KEPT, headers=foreign_host).status_code == 403


def remux(source: Path, target: Path, creation_time: str) -> bytes:
    """O mesmo vídeo regravado sem recodificar, só com outra data de criação no contêiner."""
    subprocess.run(
        [
            str(shutil.which("ffmpeg")),
            "-v",
            "error",
            "-i",
            str(source),
            "-c",
            "copy",
            "-metadata",
            f"creation_time={creation_time}",
            "-y",
            str(target),
        ],
        check=True,
    )
    return target.read_bytes()


def test_the_container_date_of_a_video_picks_the_oldest_as_the_reference(
    make_client, env: Env, tmp_path: Path
) -> None:
    base = make_video(tmp_path / "base.mp4")
    older = remux(base, tmp_path / "older.mp4", "2023-03-01T10:00:00Z")
    newer = remux(base, tmp_path / "newer.mp4", "2024-03-01T10:00:00Z")
    assert len(older) == len(newer)
    env.put("a_novo.mp4", newer)
    env.put("b_antigo.mp4", older)
    client = make_client()

    run_entry(client)

    [group] = groups(client)["groups"]
    assert names(group) == ["b_antigo.mp4", "a_novo.mp4"]


def test_a_video_member_shows_its_duration_and_serves_its_thumbnail(
    make_client, env: Env, tmp_path: Path
) -> None:
    content = make_video(tmp_path / "base.mp4", seconds=2).read_bytes()
    env.put("a.mp4", content)
    env.put("b.mp4", content)
    env.put("foto.jpg", photo(3))
    client = make_client()
    run_entry(client)

    [group] = groups(client)["groups"]

    for member in group["members"]:
        assert member["duration_seconds"] == pytest.approx(2, abs=0.2)
        response = client.get(f"/api/inventory/items/{member['item_id']}/thumbnail")
        assert response.status_code == 200
        assert response.headers["content-type"] == "image/webp"


# --- a miniatura nomeia a mídia, não o registro do grupo --------------------------------------


def test_the_thumbnail_url_names_the_media_and_serves_the_same_image_after_a_new_search(
    make_client, env: Env
) -> None:
    base = scene(8)
    env.put("a.jpg", encode(base, quality=95))
    env.put("b.jpg", encode(base.resize((800, 600)), quality=60))
    client = make_client()
    run_entry(client)

    def thumbnails() -> dict[str, tuple[int, bytes]]:
        [group] = groups(client)["groups"]
        found = {}
        for member in group["members"]:
            assert "member_id" not in member
            response = client.get(f"/api/inventory/items/{member['item_id']}/thumbnail")
            assert response.status_code == 200
            found[os.path.basename(member["path"])] = (member["item_id"], response.content)
        return found

    before = thumbnails()
    search(client)

    assert thumbnails() == before
    assert before["a.jpg"][1] != before["b.jpg"][1]


# --- voltar a ser duplicata na mesma chamada --------------------------------------------------


def group_snapshot(client: TestClient) -> list[tuple]:
    """Cada grupo com o papel, o tipo e a semelhança de cada mídia."""
    return [
        (
            group["key"],
            [
                (m["path"], m["role"], m["match"], m["similarity"], m["item_id"])
                for m in group["members"]
            ],
        )
        for group in groups(client)["groups"]
    ]


def test_returning_a_kept_copy_brings_the_group_back_without_a_job_or_a_search(
    make_client, env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, b_id = two_identical(make_client, env)
    keep(client, [b_id])
    assert groups(client)["total"] == 0
    opened: list[str] = []
    real_open = Image.open

    def spy(fp, *args, **kwargs):
        opened.append(os.fspath(fp) if isinstance(fp, str | Path) else "<stream>")
        return real_open(fp, *args, **kwargs)

    monkeypatch.setattr(Image, "open", spy)
    jobs_before = client.get("/api/jobs").json()

    assert restore(client, [b_id]).status_code == 204

    assert client.get("/api/jobs").json() == jobs_before
    [group] = groups(client)["groups"]
    assert names(group) == ["a.jpg", "b.jpg"]
    assert client.get("/api/inventory/summary").json()["duplicates"]["copies"] == 1
    assert not [path for path in opened if path.startswith(str(env.inbox))]


def test_a_returned_copy_gives_the_same_groups_as_a_new_search(make_client, env: Env) -> None:
    base = scene(8)
    env.put("a.jpg", encode(base, quality=95))
    env.put("b.jpg", encode(base, quality=95))
    env.put("c.jpg", encode(base.resize((800, 600)), quality=60))
    env.put("d.jpg", encode(base, quality=95))
    env.put("outra.jpg", photo(2))
    client = make_client()
    run_entry(client)
    [group] = groups(client)["groups"]
    chosen = next(m for m in group["members"] if m["path"].endswith("c.jpg"))
    client.post(
        f"{GROUPS}/{group['key']}/reference", json={"item_id": chosen["item_id"]}, headers=ORIGIN
    )
    keep(client, [item_id_of(client, "b.jpg"), item_id_of(client, "d.jpg")])

    assert restore(client, [item_id_of(client, "b.jpg")]).status_code == 204
    after_restore = group_snapshot(client)
    assert restore(client, [item_id_of(client, "d.jpg")]).status_code == 204
    after_both = group_snapshot(client)
    search(client)

    assert group_snapshot(client) == after_both
    assert after_restore != after_both
    assert after_both[0][1][0][0].endswith("c.jpg")
    with state(client).session() as session:
        assert session.query(DuplicateReference).count() == 1


def test_a_returned_copy_joins_the_library_group_like_a_new_search(make_client, env: Env) -> None:
    content = photo(1)
    env.configure()
    env.add_to_library("original.jpg", content)
    env.put("a.jpg", content)
    env.put("b.jpg", content)
    client = make_client()
    run_entry(client)
    keep(client, [item_id_of(client, "b.jpg")])

    restore(client, [item_id_of(client, "b.jpg")])
    snapshot = group_snapshot(client)
    search(client)

    assert group_snapshot(client) == snapshot
    assert snapshot[0][1][0][0].endswith("original.jpg")


def test_a_returned_copy_respects_the_max_similarity_of_the_search(make_client, env: Env) -> None:
    base = scene(8)
    env.put("a.jpg", encode(base, quality=95))
    env.put("b.jpg", encode(base, quality=95))
    env.put("c.jpg", encode(base.resize((800, 600)), quality=60))
    client = make_client()
    run_entry(client)
    b_id = item_id_of(client, "b.jpg")
    keep(client, [b_id])
    env.configure(digikam=False, max_similarity=99)

    restore(client, [b_id])
    snapshot = group_snapshot(client)
    search(client)

    assert group_snapshot(client) == snapshot
    [(_, members)] = snapshot
    assert [os.path.basename(path) for path, *_ in members] == ["a.jpg", "c.jpg"]


# --- desfazer o mover cópias devolve as cópias aos grupos -------------------------------------


def test_undoing_a_duplicate_move_brings_the_copies_back_to_the_groups(
    make_client, env: Env
) -> None:
    content = photo(1)
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        env.put(name, content)
    client = make_client()
    run_entry(client)
    expected = group_snapshot(client)
    job = move_all(client)
    assert groups(client)["total"] == 0

    undo(client, job["subject_id"])

    assert group_snapshot(client) == expected


# --- manter as cópias entra no Histórico ------------------------------------------------------


def test_keeping_copies_is_one_run_in_the_history_and_its_undo_returns_the_whole_batch(
    make_client, env: Env
) -> None:
    content = photo(1)
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        env.put(name, content)
    client = make_client()
    run_entry(client)
    before = group_snapshot(client)
    ids = [item_id_of(client, "b.jpg"), item_id_of(client, "c.jpg")]
    keep(client, ids)

    [run] = runs(client)
    assert (run["kind"], run["status"], run["done"], run["can_undo"]) == (
        "keep_duplicates",
        "done",
        2,
        True,
    )
    steps = undo_preview(client, run["id"])["steps"]
    assert {(step["role"], step["action"]) for step in steps} == {("keep", "unkeep")}
    assert groups(client)["total"] == 0

    undo(client, run["id"])

    assert group_snapshot(client) == before
    assert kept_names(client) == []
    undone, original = runs(client)
    assert (undone["kind"], undone["status"], undone["undoes_run_id"]) == (
        "undo",
        "done",
        run["id"],
    )
    assert original["undone"] is True and original["can_undo"] is False
    assert client.get(f"{RUNS}/{run['id']}/report").status_code == 200


def test_a_keep_run_offers_undo_only_while_some_copy_of_it_is_still_kept(
    make_client, env: Env
) -> None:
    content = photo(1)
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        env.put(name, content)
    client = make_client()
    run_entry(client)
    b_id, c_id = item_id_of(client, "b.jpg"), item_id_of(client, "c.jpg")
    keep(client, [b_id, c_id])
    [run] = runs(client)
    assert run["can_undo"] is True

    restore(client, [b_id])
    [run] = runs(client)
    assert run["can_undo"] is True

    restore(client, [c_id])
    [run] = runs(client)
    assert run["can_undo"] is False
    assert run["undone"] is False
    assert groups(client)["total"] == 1
