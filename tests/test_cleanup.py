import hashlib
import io
import os
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageFilter

from backend.config import (
    DEFAULT_BLUR_LIMIT,
    DEFAULT_MIN_SIDE,
    AppConfig,
    CleanupConfig,
    PathsConfig,
    save_config,
)
from backend.inventory.models import CleanupRound, InventoryItem
from backend.inventory.photo import make_thumbnail
from backend.inventory.signals import is_screenshot_by_name, premark_reason, sharpness_of
from helpers import ORIGIN, encode, make_video, scene
from test_duplicates import Workspace, run_entry, state
from test_move_duplicates import runs, undo, wait
from test_trash import restore

CLEANUP = "/api/cleanup"
INVENTORY_RUN = "/api/inventory/run"
CLASSIFICATION_SUMMARY = "/api/classification/summary"
FLOW = "/api/flow"
SIZE = (640, 480)


class Env(Workspace):
    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.root = root

    # As imagens de teste têm 640 x 480: o lado mínimo de 1 px deixa a resolução baixa de fora,
    # e os testes dela escolhem o lado.
    def configure(  # type: ignore[override]
        self, *, blur_limit: float = DEFAULT_BLUR_LIMIT, min_side: int = 1
    ) -> None:
        save_config(
            AppConfig(
                paths=PathsConfig(inbox=str(self.inbox), library=str(self.library)),
                cleanup=CleanupConfig(blur_limit=blur_limit, min_side=min_side),
            )
        )

    def trash(self, run_id: int) -> Path:
        return self.root / "localappdata" / "mediatagger" / "trash" / str(run_id)


@pytest.fixture
def env(app_dirs: Path) -> Env:
    workspace = Env(app_dirs)
    workspace.configure()
    return workspace


def sharp(seed: int) -> Image.Image:
    return scene(seed, SIZE)


def blurred(seed: int) -> Image.Image:
    return sharp(seed).filter(ImageFilter.GaussianBlur(6))


def with_camera(image: Image.Image) -> bytes:
    exif = Image.Exif()
    exif[0x010F] = "Marca"
    exif[0x0110] = "Modelo"
    return encode(image, "PNG", exif=exif)


def put_image(env: Env, name: str, image: Image.Image) -> None:
    fmt = "PNG" if name.lower().endswith(".png") else "JPEG"
    env.put(name, encode(image, fmt))


def premark(path: str, **signals) -> str | None:
    """A pré-marcação com os sinais que o teste dá; o que ele não dá fica como não calculado."""
    values = {
        "width": None,
        "height": None,
        "sharpness": None,
        "has_camera_data": None,
        "blur_limit": DEFAULT_BLUR_LIMIT,
        "min_side": DEFAULT_MIN_SIDE,
        **signals,
    }
    return premark_reason(path, **values)


def marked(photo: dict) -> bool:
    """A foto sai ao descartar: foi descartada por quem usa, ou é uma sugestão automática."""
    return photo["state"] in ("auto", "discarded")


def days(client: TestClient, offset: int = 0, limit: int = 10) -> dict:
    response = client.get(f"{CLEANUP}/days", params={"offset": offset, "limit": limit})
    assert response.status_code == 200, response.text
    return response.json()


def photos(client: TestClient) -> dict[str, dict]:
    """As fotos da Limpeza pelo caminho relativo à entrada."""
    return {
        photo["relative_path"].replace("\\", "/"): photo
        for day in days(client)["days"]
        for photo in day["photos"]
    }


def item_id(client: TestClient, name: str) -> int:
    return photos(client)[name]["item_id"]


def decide(client: TestClient, ids: list[int], decision: str | None):
    return client.post(
        f"{CLEANUP}/decisions", json={"item_ids": ids, "decision": decision}, headers=ORIGIN
    )


def discard_preview(client: TestClient) -> dict:
    response = client.post(f"{CLEANUP}/preview", headers=ORIGIN)
    assert response.status_code == 200, response.text
    return response.json()


def discard(client: TestClient, data: dict | None = None):
    data = discard_preview(client) if data is None else data
    return client.post(
        f"{CLEANUP}/discard", json={"fingerprint": data["fingerprint"]}, headers=ORIGIN
    )


def discard_all(client: TestClient) -> dict:
    response = discard(client)
    assert response.status_code == 200, response.text
    wait(client)
    return response.json()


def classification_eligible(client: TestClient) -> int:
    return client.get(CLASSIFICATION_SUMMARY).json()["eligible"]


# --- a pré-marcação -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        "Screenshot_20240131-153000.png",
        "screenshot 2024-01-31.jpg",
        "SCREENSHOT_1.png",
        "Captura de tela 2024-01-31.png",
        "Captura_de_tela_2024.png",
        "Evento/Natal/Screenshot_1.png",
        "Screen_Recording_20240131-153000.mp4",
        "Screenrecorder-2024-01-31.mp4",
        "Gravação de tela 2024-01-31.mp4",
    ],
)
def test_the_screenshot_names_are_recognized(path: str) -> None:
    assert is_screenshot_by_name(path)
    reason = premark(path, sharpness=500, has_camera_data=True, blur_limit=50)
    assert reason == "print"


@pytest.mark.parametrize(
    "path",
    ["Screenshots/a.jpg", "Evento/Capturas de tela/a.jpg", "evento\\SCREENSHOTS\\a.jpg"],
)
def test_a_folder_named_for_screenshots_marks_what_is_inside(path: str) -> None:
    assert premark(path, sharpness=500, has_camera_data=True, blur_limit=50) == "print"


@pytest.mark.parametrize("name", ["Screenshotter.jpg", "minha captura.jpg", "IMG_1.jpg"])
def test_other_names_are_not_screenshots(name: str) -> None:
    assert premark(name, sharpness=500, has_camera_data=True, blur_limit=50) is None


def test_a_video_is_marked_only_by_the_screen_name_never_by_sharpness_or_camera_data() -> None:
    kwargs = {"sharpness": 0.0, "has_camera_data": False, "blur_limit": 50, "kind": "video"}

    assert premark("Screen_Recording_1.mp4", **kwargs) == "print"  # type: ignore[arg-type]
    assert premark("Screenshots/filme.mp4", **kwargs) == "print"  # type: ignore[arg-type]
    assert premark("filme.mp4", **kwargs) is None  # type: ignore[arg-type]
    assert premark("filme.png", **kwargs) is None  # type: ignore[arg-type]


def test_a_png_without_camera_data_is_a_print_and_a_jpeg_without_it_is_not() -> None:
    assert premark("a.png", sharpness=500, has_camera_data=False, blur_limit=50) == "print"
    assert premark("a.png", sharpness=500, has_camera_data=True, blur_limit=50) is None
    assert premark("a.jpg", sharpness=500, has_camera_data=False, blur_limit=50) is None
    # Sem o sinal calculado, a foto não é marcada.
    assert premark("a.png", sharpness=None, has_camera_data=None, blur_limit=50) is None


def test_a_small_photo_is_low_res_and_a_large_or_unmeasured_one_is_not() -> None:
    small = {"width": 640, "height": 480}
    assert premark("a.jpg", **small) == "low_res"
    # O lado maior decide, em retrato ou paisagem, e o limite é exclusivo.
    assert premark("a.jpg", width=480, height=640) == "low_res"
    assert premark("a.jpg", width=800, height=100) is None
    assert premark("a.jpg", width=4032, height=3024) is None
    assert premark("a.jpg", width=None, height=None) is None
    assert premark("a.jpg", width=640, height=None) is None


def test_one_reason_per_photo_in_the_order_print_then_low_res_then_blurry() -> None:
    small = {"width": 640, "height": 480, "sharpness": 5.0, "has_camera_data": True}
    large = {"width": 4032, "height": 3024, "sharpness": 5.0, "has_camera_data": True}

    assert premark("Screenshot_1.png", **small) == "print"
    assert premark("a.png", **{**small, "has_camera_data": False}) == "print"
    assert premark("a.jpg", **small) == "low_res"
    assert premark("a.jpg", **large) == "blurry"


def test_a_small_video_is_not_low_res() -> None:
    assert premark("filme.mp4", kind="video", width=320, height=240) is None
    assert premark("Screen_Recording_1.mp4", kind="video", width=320, height=240) == "print"


def test_the_blur_limit_separates_sharp_from_blurred_photos_in_synthetic_pairs() -> None:
    sharp_values = []
    blurred_values = []
    for seed in range(1, 9):
        sharp_values.append(sharpness_of(make_thumbnail(scene(seed, (1000, 750)))))
        strong_blur = scene(seed, (1000, 750)).filter(ImageFilter.GaussianBlur(6))
        blurred_values.append(sharpness_of(make_thumbnail(strong_blur)))
    assert min(sharp_values) > DEFAULT_BLUR_LIMIT * 3
    assert max(blurred_values) < DEFAULT_BLUR_LIMIT / 1.2
    for value in blurred_values:
        reason = premark(
            "a.jpg", sharpness=value, has_camera_data=True, blur_limit=DEFAULT_BLUR_LIMIT
        )
        assert reason == "blurry"


def test_the_inventory_stores_the_signals_and_marks_by_reason(env: Env, make_client) -> None:
    put_image(env, "boa.jpg", sharp(1))
    put_image(env, "tremida.jpg", blurred(2))
    put_image(env, "Screenshot_1.png", sharp(3))
    put_image(env, "tela.png", sharp(4))
    env.put("com camera.png", with_camera(sharp(5)))
    put_image(env, "sem exif.jpg", sharp(6))
    put_image(env, "Screenshots/qualquer.jpg", sharp(7))
    client = make_client()
    run_entry(client)

    found = photos(client)

    assert {name: photo["reason"] for name, photo in found.items()} == {
        "boa.jpg": None,
        "tremida.jpg": "blurry",
        "Screenshot_1.png": "print",
        "tela.png": "print",
        "com camera.png": None,
        "sem exif.jpg": None,
        "Screenshots/qualquer.jpg": "print",
    }
    assert all(photo["sharpness"] is not None for photo in found.values())
    assert marked(found["tremida.jpg"]) and not marked(found["boa.jpg"])
    summary = client.get(f"{CLEANUP}/summary").json()
    assert (summary["photos"], summary["marked"], summary["missing_signals"]) == (7, 4, 0)


def test_the_remark_applies_a_new_limit_to_the_stored_values(env: Env, make_client) -> None:
    put_image(env, "boa.jpg", sharp(1))
    client = make_client()
    run_entry(client)
    assert photos(client)["boa.jpg"]["reason"] is None

    env.configure(blur_limit=100000)
    response = client.post(f"{CLEANUP}/remark", headers=ORIGIN)

    assert response.status_code == 204
    assert photos(client)["boa.jpg"]["reason"] == "blurry"
    env.configure(blur_limit=0)
    client.post(f"{CLEANUP}/remark", headers=ORIGIN)
    assert photos(client)["boa.jpg"]["reason"] is None


def premarked_limits(client: TestClient) -> tuple[float | None, int | None]:
    summary = client.get(f"{CLEANUP}/summary").json()
    return summary["premarked_blur_limit"], summary["premarked_min_side"]


def test_the_summary_has_no_premarked_limits_before_any_marking(env: Env, make_client) -> None:
    client = make_client()

    assert premarked_limits(client) == (None, None)


def test_the_inventory_stores_the_limits_it_marked_with(env: Env, make_client) -> None:
    put_image(env, "boa.jpg", sharp(1))
    env.configure(blur_limit=77, min_side=123)
    client = make_client()

    run_entry(client)

    assert premarked_limits(client) == (77, 123)


def test_the_remark_stores_the_limits_in_a_single_row(env: Env, make_client) -> None:
    put_image(env, "boa.jpg", sharp(1))
    client = make_client()
    run_entry(client)

    env.configure(blur_limit=55, min_side=200)
    client.post(f"{CLEANUP}/remark", headers=ORIGIN)
    assert premarked_limits(client) == (55, 200)

    env.configure(blur_limit=60, min_side=210)
    client.post(f"{CLEANUP}/remark", headers=ORIGIN)
    assert premarked_limits(client) == (60, 210)
    with state(client).session() as session:
        assert session.query(CleanupRound).count() == 1


def test_the_signals_job_stores_the_limits_it_marked_with(env: Env, make_client) -> None:
    put_image(env, "tremida.jpg", blurred(1))
    client = make_client()
    run_entry(client)
    with state(client).session() as session:
        for item in session.query(InventoryItem):
            item.sharpness = None
            item.has_camera_data = None
        session.commit()

    env.configure(blur_limit=88, min_side=150)
    client.post(f"{CLEANUP}/signals", headers=ORIGIN)
    wait(client)

    assert premarked_limits(client) == (88, 150)


def test_the_signals_job_fills_in_the_photos_that_were_inventoried_before(
    env: Env, make_client
) -> None:
    put_image(env, "tremida.jpg", blurred(1))
    put_image(env, "tela.png", sharp(2))
    client = make_client()
    run_entry(client)
    with state(client).session() as session:
        for item in session.query(InventoryItem):
            item.sharpness = None
            item.has_camera_data = None
            item.cleanup_reason = None
        session.commit()
    assert client.get(f"{CLEANUP}/summary").json()["missing_signals"] == 2

    response = client.post(f"{CLEANUP}/signals", headers=ORIGIN)
    assert response.status_code == 200, response.text
    wait(client)

    assert response.json()["kind"] == "cleanup_signals"
    assert client.get(f"{CLEANUP}/summary").json()["missing_signals"] == 0
    found = photos(client)
    assert (found["tremida.jpg"]["reason"], found["tela.png"]["reason"]) == ("blurry", "print")


def test_the_minimum_side_marks_small_photos_and_the_remark_keeps_the_decisions(
    env: Env, make_client
) -> None:
    put_image(env, "pequena.jpg", sharp(1))
    put_image(env, "decidida.jpg", sharp(2))
    put_image(env, "grande.jpg", scene(3, (1000, 800)))
    client = make_client()
    run_entry(client)
    assert all(photo["reason"] is None for photo in photos(client).values())
    decide(client, [item_id(client, "decidida.jpg")], "keep")

    env.configure(min_side=800)
    assert client.post(f"{CLEANUP}/remark", headers=ORIGIN).status_code == 204

    found = photos(client)
    assert found["pequena.jpg"]["reason"] == "low_res"
    assert found["pequena.jpg"]["state"] == "auto"
    # A decisão de quem usa fica; o motivo muda, mas a foto segue mantida.
    assert (found["decidida.jpg"]["reason"], found["decidida.jpg"]["state"]) == ("low_res", "kept")
    assert found["grande.jpg"]["reason"] is None

    env.configure(min_side=100)
    client.post(f"{CLEANUP}/remark", headers=ORIGIN)
    found = photos(client)
    assert found["pequena.jpg"]["reason"] is None
    assert found["decidida.jpg"]["state"] == "kept"


def test_the_inventory_marks_small_photos_with_the_configured_minimum_side(
    env: Env, make_client
) -> None:
    put_image(env, "pequena.jpg", blurred(1))
    put_image(env, "grande.jpg", scene(2, (1000, 800)))
    env.configure(min_side=800)
    client = make_client()
    run_entry(client)

    found = photos(client)

    # A pequena também está tremida: o motivo é um só, e a resolução baixa vence.
    assert found["pequena.jpg"]["reason"] == "low_res"
    assert found["grande.jpg"]["reason"] is None


# --- os estados e as abas -------------------------------------------------------------------


def states_env(env: Env, make_client) -> TestClient:
    """Uma foto em cada estado: `livre` sem decisão, `tela.png` automática, `fora.jpg` descartada
    por quem usa e `fica.jpg` mantida."""
    stamps = {
        "livre.jpg": datetime(2024, 1, 2, 9),
        "tela.png": datetime(2024, 1, 2, 10),
        "fora.jpg": datetime(2024, 3, 5, 9),
        "fica.jpg": datetime(2024, 3, 5, 10),
    }
    for seed, (name, stamp) in enumerate(stamps.items(), start=1):
        path = env.inbox / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(encode(sharp(seed), "PNG" if name.endswith(".png") else "JPEG"))
        os.utime(path, (stamp.timestamp(), stamp.timestamp()))
    client = make_client()
    run_entry(client)
    decide(client, [item_id(client, "fora.jpg")], "discard")
    decide(client, [item_id(client, "fica.jpg")], "keep")
    return client


def state_days(client: TestClient, state: str, **params: int | str) -> dict:
    response = client.get(f"{CLEANUP}/days", params={"state": state, **params})
    assert response.status_code == 200, response.text
    return response.json()


def test_each_photo_carries_one_of_the_four_states(env: Env, make_client) -> None:
    client = states_env(env, make_client)

    found = photos(client)

    assert {name: photo["state"] for name, photo in found.items()} == {
        "livre.jpg": "none",
        "tela.png": "auto",
        "fora.jpg": "discarded",
        "fica.jpg": "kept",
    }
    # Voltar a "sem decisão" devolve a sugestão automática.
    decide(client, [item_id(client, "tela.png")], "keep")
    assert photos(client)["tela.png"]["state"] == "kept"
    decide(client, [item_id(client, "tela.png")], None)
    assert photos(client)["tela.png"]["state"] == "auto"


def test_the_summary_counts_the_four_states(env: Env, make_client) -> None:
    client = states_env(env, make_client)

    summary = client.get(f"{CLEANUP}/summary").json()

    assert (summary["photos"], summary["none"], summary["auto"]) == (4, 1, 1)
    assert (summary["discarded"], summary["kept"], summary["marked"]) == (1, 1, 2)


def test_the_summary_counts_the_automatic_photos_by_reason(env: Env, make_client) -> None:
    put_image(env, "pequena.jpg", sharp(1))
    put_image(env, "tremida.jpg", scene(2, (1000, 800)).filter(ImageFilter.GaussianBlur(6)))
    put_image(env, "tremida-2.jpg", scene(3, (1000, 800)).filter(ImageFilter.GaussianBlur(6)))
    put_image(env, "nitida.jpg", scene(4, (1000, 800)))
    put_image(env, "fora.jpg", sharp(5))
    (env.inbox / "Screenshot_20240131-153000.png").write_bytes(encode(sharp(6), "PNG"))
    env.configure(min_side=800)
    client = make_client()
    run_entry(client)
    # A decidida por quem usa deixa de ser automática: não entra na conta por motivo.
    decide(client, [item_id(client, "fora.jpg")], "discard")

    summary = client.get(f"{CLEANUP}/summary").json()

    assert summary["auto"] == sum(entry["count"] for entry in summary["auto_by_reason"])
    assert summary["auto_by_reason"] == [
        {"reason": "blurry", "count": 2},
        {"reason": "low_res", "count": 1},
        {"reason": "print", "count": 1},
    ]


@pytest.mark.parametrize(
    ("state", "names", "total_days"),
    [
        ("all", ["livre.jpg", "tela.png", "fora.jpg", "fica.jpg"], 2),
        ("none", ["livre.jpg"], 1),
        ("auto", ["tela.png"], 1),
        ("discarded", ["fora.jpg"], 1),
        ("kept", ["fica.jpg"], 1),
    ],
)
def test_the_days_keep_only_the_photos_of_the_requested_state(
    env: Env, make_client, state: str, names: list[str], total_days: int
) -> None:
    client = states_env(env, make_client)

    page = state_days(client, state)

    assert [photo["relative_path"] for day in page["days"] for photo in day["photos"]] == names
    assert page["total_photos"] == len(names)
    assert page["total_days"] == total_days


def tab_decisions(client: TestClient, **params: str) -> dict[int, str | None]:
    response = client.get(f"{CLEANUP}/decisions", params=params)
    assert response.status_code == 200, response.text
    return {entry["item_id"]: entry["decision"] for entry in response.json()}


def test_the_tab_decisions_list_every_photo_with_its_current_decision(
    env: Env, make_client
) -> None:
    client = states_env(env, make_client)
    found = photos(client)

    assert tab_decisions(client) == {
        found["livre.jpg"]["item_id"]: None,
        found["tela.png"]["item_id"]: None,
        found["fora.jpg"]["item_id"]: "discard",
        found["fica.jpg"]["item_id"]: "keep",
    }


@pytest.mark.parametrize(
    ("state", "names"),
    [
        ("all", ["livre.jpg", "tela.png", "fora.jpg", "fica.jpg"]),
        ("none", ["livre.jpg"]),
        ("auto", ["tela.png"]),
        ("discarded", ["fora.jpg"]),
        ("kept", ["fica.jpg"]),
    ],
)
def test_the_tab_decisions_follow_the_same_filter_as_the_days(
    env: Env, make_client, state: str, names: list[str]
) -> None:
    client = states_env(env, make_client)
    listed = [
        photo["item_id"] for day in state_days(client, state)["days"] for photo in day["photos"]
    ]

    assert list(tab_decisions(client, state=state)) == listed
    assert listed == [photos(client)[name]["item_id"] for name in names]


def test_a_decision_with_more_ids_than_one_batch_is_stored_for_all(
    env: Env, make_client, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = states_env(env, make_client)
    monkeypatch.setattr("backend.cleanup.service.SQL_IN_BATCH", 2)
    ids = list(tab_decisions(client))
    assert len(ids) > 2

    assert decide(client, ids, "keep").status_code == 204

    assert set(tab_decisions(client).values()) == {"keep"}


def test_the_state_defaults_to_all_and_a_day_without_photos_of_it_does_not_appear(
    env: Env, make_client
) -> None:
    client = states_env(env, make_client)

    assert days(client)["total_photos"] == 4
    assert [day["day"] for day in state_days(client, "none")["days"]] == ["2024-01-02"]
    assert [day["day"] for day in state_days(client, "kept")["days"]] == ["2024-03-05"]


def test_the_days_of_a_state_page_by_day(env: Env, make_client) -> None:
    client = states_env(env, make_client)
    # Os dois dias passam a ter uma foto sem decisão.
    decide(client, [item_id(client, "fora.jpg")], None)
    decide(client, [item_id(client, "fica.jpg")], None)
    with state(client).session() as session:
        for item in session.query(InventoryItem):
            item.cleanup_reason = None
        session.commit()

    first = state_days(client, "none", offset=0, limit=1)
    second = state_days(client, "none", offset=1, limit=1)

    assert (first["total_days"], first["total_photos"]) == (2, 4)
    assert [day["day"] for day in first["days"]] == ["2024-01-02"]
    assert [day["day"] for day in second["days"]] == ["2024-03-05"]
    assert len(second["days"][0]["photos"]) == 2


def test_the_days_after_a_day_do_not_shift_when_photos_change_state(env: Env, make_client) -> None:
    client = states_env(env, make_client)
    # Os dois dias passam a ter só fotos sem decisão.
    decide(client, [item_id(client, "fora.jpg"), item_id(client, "fica.jpg")], None)
    with state(client).session() as session:
        for item in session.query(InventoryItem):
            item.cleanup_reason = None
        session.commit()
    first = state_days(client, "none", limit=1)
    assert [day["day"] for day in first["days"]] == ["2024-01-02"]

    # O primeiro dia sai da aba: o `offset` já aponta para depois do segundo, o `after` não.
    decide(client, [item_id(client, "livre.jpg"), item_id(client, "tela.png")], "keep")
    by_offset = state_days(client, "none", offset=1, limit=1)
    after = state_days(client, "none", limit=1, after="2024-01-02")

    assert by_offset["days"] == []
    assert [day["day"] for day in after["days"]] == ["2024-03-05"]


def test_an_unknown_state_is_refused(env: Env, make_client) -> None:
    client = make_client()
    assert client.get(f"{CLEANUP}/days", params={"state": "outro"}).status_code == 422


# --- os dias --------------------------------------------------------------------------------


def test_the_photos_come_grouped_by_day_in_order_and_page_by_day(env: Env, make_client) -> None:
    stamps = {
        "c.jpg": datetime(2024, 3, 5, 10),
        "a.jpg": datetime(2024, 1, 2, 9),
        "b.jpg": datetime(2024, 1, 2, 18),
    }
    for seed, (name, stamp) in enumerate(stamps.items(), start=1):
        path = env.put(name, encode(sharp(seed)))
        os.utime(path, (stamp.timestamp(), stamp.timestamp()))
    client = make_client()
    run_entry(client)

    page = days(client)

    assert (page["total_days"], page["total_photos"]) == (2, 3)
    assert [day["day"] for day in page["days"]] == ["2024-01-02", "2024-03-05"]
    assert [photo["relative_path"] for photo in page["days"][0]["photos"]] == ["a.jpg", "b.jpg"]
    second = days(client, offset=1, limit=1)
    assert [day["day"] for day in second["days"]] == ["2024-03-05"]
    assert second["total_days"] == 2


def test_a_video_enters_the_grid_with_the_duration_and_other_files_stay_out(
    env: Env, make_client
) -> None:
    put_image(env, "a.jpg", sharp(1))
    make_video(env.inbox / "filme.mp4", seconds=2)
    env.put("nota.txt", b"texto")
    env.put("quebrado.mp4", b"nao e um video de verdade")
    client = make_client()
    run_entry(client)

    found = photos(client)

    assert sorted(found) == ["a.jpg", "filme.mp4"]
    video = found["filme.mp4"]
    assert (video["kind"], video["duration_seconds"]) == ("video", pytest.approx(2, abs=0.1))
    assert (found["a.jpg"]["kind"], found["a.jpg"]["duration_seconds"]) == ("photo", None)
    assert client.get(f"/api/inventory/items/{video['item_id']}/thumbnail").status_code == 200
    summary = client.get(f"{CLEANUP}/summary").json()
    assert summary["photos"] == 2


def test_a_video_is_not_premarked_as_blurry_but_a_screen_recording_is_a_print(
    env: Env, make_client
) -> None:
    make_video(env.inbox / "filme.mp4")
    make_video(env.inbox / "Screen_Recording_20240131.mp4", seconds=2)
    client = make_client()
    run_entry(client)
    # Mesmo com a nitidez do quadro abaixo do limite, o vídeo não sai sugerido.
    with state(client).session() as session:
        for item in session.query(InventoryItem):
            item.sharpness = 0.0
        session.commit()
    client.post(f"{CLEANUP}/remark", headers=ORIGIN)

    found = photos(client)

    assert (found["filme.mp4"]["reason"], marked(found["filme.mp4"])) == (
        None,
        False,
    )
    assert found["Screen_Recording_20240131.mp4"]["reason"] == "print"
    # O vídeo se descarta à mão.
    decide(client, [found["filme.mp4"]["item_id"]], "discard")
    assert marked(photos(client)["filme.mp4"])


def test_discarding_a_video_sends_it_to_the_trash_with_the_sidecar(env: Env, make_client) -> None:
    make_video(env.inbox / "filme.mp4")
    (env.inbox / "filme.mp4.xmp").write_bytes(b"tags")
    client = make_client()
    run_entry(client)
    decide(client, [item_id(client, "filme.mp4")], "discard")

    job = discard_all(client)

    trash = env.trash(job["subject_id"])
    assert (trash / "filme.mp4").exists()
    assert (trash / "filme.mp4.xmp").read_bytes() == b"tags"
    assert not (env.inbox / "filme.mp4").exists()


# --- a decisão ------------------------------------------------------------------------------


def test_the_decision_is_saved_and_the_marking_follows_it(env: Env, make_client) -> None:
    put_image(env, "boa.jpg", sharp(1))
    put_image(env, "tremida.jpg", blurred(2))
    client = make_client()
    run_entry(client)
    good, blurry = item_id(client, "boa.jpg"), item_id(client, "tremida.jpg")

    assert decide(client, [good], "discard").status_code == 204
    assert decide(client, [blurry], "keep").status_code == 204

    found = photos(client)
    assert (found["boa.jpg"]["decision"], marked(found["boa.jpg"])) == (
        "discard",
        True,
    )
    assert (
        found["tremida.jpg"]["decision"],
        marked(found["tremida.jpg"]),
    ) == ("keep", False)
    summary = client.get(f"{CLEANUP}/summary").json()
    assert (summary["marked"], summary["kept"]) == (1, 1)

    assert decide(client, [good, blurry], None).status_code == 204
    found = photos(client)
    assert found["boa.jpg"]["decision"] is None and not marked(found["boa.jpg"])
    assert marked(found["tremida.jpg"])


def test_a_decision_without_photos_is_refused(env: Env, make_client) -> None:
    client = make_client()
    assert decide(client, [], "discard").status_code == 400


# --- a Classificação e o fluxo --------------------------------------------------------------


def test_the_classification_leaves_out_the_marked_photo_and_takes_the_kept_one(
    env: Env, make_client
) -> None:
    put_image(env, "boa.jpg", sharp(1))
    put_image(env, "tremida.jpg", blurred(2))
    put_image(env, "tela.png", sharp(3))
    client = make_client()
    run_entry(client)
    assert classification_eligible(client) == 1
    assert client.get(CLASSIFICATION_SUMMARY).json()["pending_cleanup"] == 2

    decide(client, [item_id(client, "tremida.jpg")], "keep")
    assert classification_eligible(client) == 2
    assert client.get(CLASSIFICATION_SUMMARY).json()["pending_cleanup"] == 1

    decide(client, [item_id(client, "boa.jpg")], "discard")
    assert classification_eligible(client) == 1
    assert client.get(CLASSIFICATION_SUMMARY).json()["pending_cleanup"] == 2


def test_the_flow_counts_the_marked_photos(env: Env, make_client) -> None:
    put_image(env, "boa.jpg", sharp(1))
    put_image(env, "tremida.jpg", blurred(2))
    put_image(env, "Screenshot_1.png", sharp(3))
    client = make_client()
    run_entry(client)
    assert client.get(FLOW).json()["cleanup"] == 2

    decide(client, [item_id(client, "tremida.jpg")], "keep")

    assert client.get(FLOW).json()["cleanup"] == 1


# --- descartar e desfazer -------------------------------------------------------------------


def test_discarding_sends_the_marked_photos_to_the_trash_and_undo_brings_them_back(
    env: Env, make_client
) -> None:
    put_image(env, "boa.jpg", sharp(1))
    put_image(env, "Evento/tela.png", sharp(2))
    put_image(env, "decidida.jpg", sharp(3))
    sidecar = env.inbox / "Evento" / "tela.png.xmp"
    sidecar.write_bytes(b"tags")
    original = (env.inbox / "Evento" / "tela.png").read_bytes()
    client = make_client()
    run_entry(client)
    decide(client, [item_id(client, "decidida.jpg")], "discard")

    data = discard_preview(client)
    assert [item["relative_path"].replace("\\", "/") for item in data["items"]] == [
        "Evento/tela.png",
        "decidida.jpg",
    ]
    assert data["size_bytes"] == sum(item["size"] for item in data["items"])
    assert [item["has_sidecar"] for item in data["items"]] == [True, False]
    job = discard_all(client)

    assert job["kind"] == "cleanup"
    trash = env.trash(job["subject_id"])
    assert (trash / "Evento" / "tela.png").read_bytes() == original
    assert (trash / "Evento" / "tela.png.xmp").read_bytes() == b"tags"
    assert (trash / "decidida.jpg").exists()
    assert not (env.inbox / "Evento" / "tela.png").exists()
    assert (env.inbox / "boa.jpg").exists()
    [run] = runs(client)
    assert (run["kind"], run["status"], run["done"], run["can_undo"]) == (
        "cleanup",
        "done",
        3,
        True,
    )
    assert list(photos(client)) == ["boa.jpg"]

    undo(client, run["id"])

    back = env.inbox / "Evento" / "tela.png"
    assert hashlib.sha256(back.read_bytes()).hexdigest() == hashlib.sha256(original).hexdigest()
    assert sidecar.read_bytes() == b"tags"
    found = photos(client)
    assert set(found) == {"boa.jpg", "Evento/tela.png", "decidida.jpg"}
    # A foto volta sem decisão: a que era só decidida deixa de estar marcada, a print volta a ser
    # sugerida.
    assert found["decidida.jpg"]["decision"] is None and not marked(found["decidida.jpg"])
    assert found["Evento/tela.png"]["decision"] is None and marked(found["Evento/tela.png"])


def test_restoring_from_the_trash_brings_the_photo_back_without_a_decision(
    env: Env, make_client
) -> None:
    put_image(env, "decidida.jpg", sharp(1))
    client = make_client()
    run_entry(client)
    decide(client, [item_id(client, "decidida.jpg")], "discard")
    discard_all(client)
    items = client.get("/api/trash/items").json()
    ids = [item["operation_id"] for group in items["groups"] for item in group["items"]]

    restore(client, ids)

    assert (env.inbox / "decidida.jpg").exists()
    found = photos(client)
    assert found["decidida.jpg"]["decision"] is None and not marked(found["decidida.jpg"])


def test_a_preview_that_changed_answers_409_and_touches_nothing(env: Env, make_client) -> None:
    put_image(env, "tela.png", sharp(1))
    put_image(env, "outra.jpg", sharp(2))
    client = make_client()
    run_entry(client)
    seen = discard_preview(client)
    decide(client, [item_id(client, "outra.jpg")], "discard")

    response = discard(client, seen)
    wait(client)

    assert response.status_code == 409
    body = response.json()
    assert len(body["preview"]["items"]) == 2
    assert body["preview"]["fingerprint"] != seen["fingerprint"]
    assert (env.inbox / "tela.png").exists() and (env.inbox / "outra.jpg").exists()
    assert runs(client) == []
    assert not (env.root / "localappdata" / "mediatagger" / "trash").exists() or not any(
        (env.root / "localappdata" / "mediatagger" / "trash").iterdir()
    )


def test_discarding_with_nothing_marked_is_refused(env: Env, make_client) -> None:
    put_image(env, "boa.jpg", sharp(1))
    client = make_client()
    run_entry(client)
    data = discard_preview(client)
    assert data["items"] == []

    response = discard(client, data)
    wait(client)

    assert response.status_code == 400
    assert runs(client) == []
    assert (env.inbox / "boa.jpg").exists()


# --- a lupa ---------------------------------------------------------------------------------


def test_the_zoom_serves_a_resized_cached_preview_and_never_the_original(
    env: Env, make_client
) -> None:
    env.put("grande.jpg", encode(scene(1, (2400, 1800))))
    original = (env.inbox / "grande.jpg").read_bytes()
    client = make_client()
    run_entry(client)
    photo_id = item_id(client, "grande.jpg")

    response = client.get(f"{CLEANUP}/items/{photo_id}/zoom")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/webp"
    with Image.open(io.BytesIO(response.content)) as image:
        assert max(image.size) == 1600
    assert response.content != original
    assert client.get(f"{CLEANUP}/items/{photo_id}/zoom").content == response.content
    assert (env.inbox / "grande.jpg").read_bytes() == original
    assert client.get(f"{CLEANUP}/items/99999/zoom").status_code == 404


def test_the_zoom_of_a_video_is_its_middle_frame(env: Env, make_client) -> None:
    make_video(env.inbox / "filme.mp4", seconds=2, size="640x360")
    original = (env.inbox / "filme.mp4").read_bytes()
    client = make_client()
    run_entry(client)

    response = client.get(f"{CLEANUP}/items/{item_id(client, 'filme.mp4')}/zoom")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/webp"
    with Image.open(io.BytesIO(response.content)) as image:
        assert image.size == (640, 360)
    assert (env.inbox / "filme.mp4").read_bytes() == original


def test_the_video_route_serves_the_file_in_ranges_and_only_for_videos(
    env: Env, make_client
) -> None:
    make_video(env.inbox / "filme.mp4", seconds=2, size="640x360")
    env.put("foto.jpg", encode(scene(1, (800, 600))))
    original = (env.inbox / "filme.mp4").read_bytes()
    client = make_client()
    run_entry(client)
    video_id = item_id(client, "filme.mp4")

    whole = client.get(f"{CLEANUP}/items/{video_id}/video")
    part = client.get(f"{CLEANUP}/items/{video_id}/video", headers={"Range": "bytes=0-99"})

    assert whole.status_code == 200
    assert whole.headers["content-type"] == "video/mp4"
    assert whole.content == original
    assert part.status_code == 206
    assert part.content == original[:100]
    assert client.get(f"{CLEANUP}/items/{item_id(client, 'foto.jpg')}/video").status_code == 404
    assert client.get(f"{CLEANUP}/items/99999/video").status_code == 404
    assert (env.inbox / "filme.mp4").read_bytes() == original
