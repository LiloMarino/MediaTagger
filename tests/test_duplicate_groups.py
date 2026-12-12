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
from backend.inventory.models import DuplicateGroup, DuplicateReference, InventoryItem
from helpers import ORIGIN, encode, make_video, scene
from test_duplicates import run_entry, state
from test_move_duplicates import (
    Env,
    hold_executor,
    move_all,
    photo,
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
    queued = [group.id for group in plan_classification(session).queue]
    return sorted(
        session.scalars(select(GroupMember.item_id).where(GroupMember.group_id.in_(queued)))
    )


def test_the_reference_and_the_unticked_copy_stay_in_the_ordinary_flow_after_the_move(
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
        queue = _queued_items(session)
        assert session.query(DuplicateGroup).count() == 0
    assert queue == sorted([ids["a.jpg"], ids["b.jpg"]])
    assert groups(client)["total"] == 0


def test_the_new_routes_check_origin_and_host(make_client) -> None:
    client = make_client()

    foreign_origin = {"Origin": "http://outro.test"}
    assert client.post(SEARCH, headers=foreign_origin).status_code == 403
    reference = f"{GROUPS}/x/reference"
    assert client.post(reference, json={"item_id": 1}, headers=foreign_origin).status_code == 403
    foreign_host = {"Host": "outro.test", **ORIGIN}
    assert client.get(GROUPS, headers=foreign_host).status_code == 403
    assert client.post(SEARCH, headers=foreign_host).status_code == 403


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
        response = client.get(f"/api/duplicates/members/{member['member_id']}/thumbnail")
        assert response.status_code == 200
        assert response.headers["content-type"] == "image/webp"
