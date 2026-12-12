import base64
import io
import json
from pathlib import Path
from urllib.parse import quote

import httpx
from PIL import Image

from backend import llm
from backend.classification.group_call import NEW_TAG
from backend.config import (
    AppConfig,
    ClassificationConfig,
    DigikamConfig,
    ModelConfig,
    save_config,
)
from backend.llm import NONE_OF_THESE
from helpers import (
    ORIGIN,
    add_album,
    add_image,
    add_root,
    add_tag,
    create_digikam_db,
    digikam_connection,
    fake_model_server,
    image_bytes,
    lm_studio_model,
)

URL = "/api/classify/test"


def setup_config(root: Path, *, database: bool = True, model: str = "um-modelo") -> None:
    path = ""
    if database:
        folder = root / "banco"
        folder.mkdir()
        db = create_digikam_db(folder / "digikam4.db")
        with digikam_connection(db) as connection:
            add_tag(connection, 1, 0, "Evento")
            add_tag(connection, 2, 1, "Natal")
            add_tag(connection, 3, 0, "Conteúdo")
            add_tag(connection, 4, 3, "Comida")
            add_tag(connection, 5, 1, "Aniversário")
            add_root(connection, 1, f"volumeid:?path={quote(root.as_posix(), safe='/:')}", "")
            add_album(connection, 1, 1, "/")
            # Uma mídia da Biblioteca com o Natal perto de 24/12, em 2023.
            add_image(connection, 1, 1, "natal.jpg", 2, taken="2023-12-24T19:00:00.000")
        path = str(db)
    save_config(
        AppConfig(
            digikam=DigikamConfig(database=path),
            model=ModelConfig(
                base_url="http://modelo.test/v1",
                name=model,
                max_side=64,
                timeout_seconds=7,
            ),
            classification=ClassificationConfig(events_branch="Evento"),
        )
    )


def upload(client, data: bytes, *, name: str = "foto.jpg"):
    return client.post(URL, files={"file": (name, data, "image/jpeg")}, headers=ORIGIN)


def model_replying(content: str, seen: list[httpx.Request] | None = None):
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    return handler


def group_reply(group_tag: str, description: str = "Uma ceia.", new_tag=("", "")) -> str:
    return json.dumps(
        {
            "group_tag": group_tag,
            "new_tag": {"branch": new_tag[0], "name": new_tag[1]},
            "outliers": [],
            "description": description,
        },
        ensure_ascii=False,
    )


def schema_of(request: httpx.Request) -> dict:
    return json.loads(request.content)["response_format"]["json_schema"]["schema"]


def test_the_photo_is_asked_as_a_group_of_one(make_client, app_dirs: Path) -> None:
    setup_config(app_dirs)
    seen: list[httpx.Request] = []
    client = make_client(model_replying(group_reply("Evento/Natal"), seen))

    response = upload(client, image_bytes((200, 100), orientation=6))

    assert response.status_code == 200
    body = response.json()
    assert body["model"] == "um-modelo"
    assert body["preview"].startswith("data:image/jpeg;base64,")
    assert body["seconds"] >= 0
    assert body["outcome"] == {
        "kind": "suggestion",
        "tag": "Evento/Natal",
        "new_tag": None,
        "description": "Uma ceia.",
        "calendar": [],
    }

    (request,) = seen
    properties = schema_of(request)["properties"]
    assert sorted(properties["group_tag"]["enum"]) == sorted(
        ["Evento/Natal", "Evento/Aniversário", "Conteúdo/Comida", NONE_OF_THESE, NEW_TAG]
    )
    assert properties["new_tag"]["properties"]["branch"]["enum"] == ["Evento", "Conteúdo", ""]
    sent_text = json.loads(request.content)["messages"][0]["content"][0]["text"]
    assert "mosaico de 1 mídia" in sent_text


def test_the_exif_date_brings_the_calendar_of_the_library(make_client, app_dirs: Path) -> None:
    setup_config(app_dirs)
    seen: list[httpx.Request] = []
    client = make_client(model_replying(group_reply("Evento/Natal"), seen))

    body = upload(client, image_bytes((200, 100), taken="2024:12:25 10:00:00")).json()

    assert body["outcome"]["calendar"] == [{"tag": "Evento/Natal", "media": 1, "years": [2023]}]
    sent_text = json.loads(seen[0].content)["messages"][0]["content"][0]["text"]
    assert "Foram tiradas em 25/12/2024 às 10:00" in sent_text
    assert "Evento/Natal: 1 mídia, em 2023" in sent_text


def test_a_new_tag_answer_carries_the_branch_and_the_name(make_client, app_dirs: Path) -> None:
    setup_config(app_dirs)
    reply = group_reply(NEW_TAG, new_tag=("Evento", "Formatura"))
    client = make_client(model_replying(reply))

    outcome = upload(client, image_bytes()).json()["outcome"]

    assert outcome["tag"] is None
    assert outcome["new_tag"] == {"branch": "Evento", "name": "Formatura"}


def test_none_of_these_is_an_answer_without_a_tag(make_client, app_dirs: Path) -> None:
    setup_config(app_dirs)
    client = make_client(model_replying(group_reply(NONE_OF_THESE, "Uma parede.")))

    outcome = upload(client, image_bytes()).json()["outcome"]

    assert outcome["kind"] == "suggestion"
    assert outcome["tag"] is None
    assert outcome["new_tag"] is None


def test_the_preview_is_the_reduced_and_oriented_image(make_client, app_dirs: Path) -> None:
    setup_config(app_dirs)
    client = make_client(model_replying(group_reply(NONE_OF_THESE)))

    body = upload(client, image_bytes((400, 200), orientation=6)).json()

    jpeg = base64.b64decode(body["preview"].split(",", 1)[1])
    assert Image.open(io.BytesIO(jpeg)).size == (32, 64)


def test_a_model_failure_is_a_result_not_an_error(make_client, app_dirs: Path) -> None:
    setup_config(app_dirs)
    client = make_client(lambda request: httpx.Response(500, text="quebrou"))

    response = upload(client, image_bytes())

    assert response.status_code == 200
    assert response.json()["outcome"] == {
        "kind": "failure",
        "reason": "erro HTTP 500",
        "raw_text": "quebrou",
        "error_kind": "http",
    }


def test_the_tag_list_is_read_again_on_every_call(make_client, app_dirs: Path) -> None:
    setup_config(app_dirs)
    seen: list[httpx.Request] = []
    client = make_client(model_replying(group_reply(NONE_OF_THESE), seen))
    upload(client, image_bytes())

    database = app_dirs / "banco" / "digikam4.db"
    with digikam_connection(database) as connection:
        add_tag(connection, 6, 1, "Formatura")
    upload(client, image_bytes())

    def tags_of(request: httpx.Request) -> list[str]:
        return schema_of(request)["properties"]["group_tag"]["enum"]

    assert "Evento/Formatura" not in tags_of(seen[0])
    assert "Evento/Formatura" in tags_of(seen[1])


def test_without_a_model_the_route_answers_400(make_client, app_dirs: Path) -> None:
    setup_config(app_dirs, model="")
    response = upload(make_client(model_replying("{}")), image_bytes())
    assert response.status_code == 400
    assert "modelo" in response.json()["detail"]


def test_without_the_database_the_route_answers_400(make_client, app_dirs: Path) -> None:
    setup_config(app_dirs, database=False)
    response = upload(make_client(model_replying("{}")), image_bytes())
    assert response.status_code == 400
    assert "digiKam" in response.json()["detail"]


def test_a_database_that_does_not_open_answers_400(make_client, app_dirs: Path) -> None:
    setup_config(app_dirs)
    (app_dirs / "banco" / "digikam4.db").unlink()
    response = upload(make_client(model_replying("{}")), image_bytes())
    assert response.status_code == 400
    assert "banco do digiKam" in response.json()["detail"]


def test_a_file_that_is_not_an_image_answers_400(make_client, app_dirs: Path) -> None:
    setup_config(app_dirs)
    response = upload(make_client(model_replying("{}")), b"nao e imagem", name="nota.txt")
    assert response.status_code == 400


def test_the_route_requires_the_app_origin(make_client, app_dirs: Path) -> None:
    setup_config(app_dirs)
    client = make_client(model_replying("{}"))
    response = client.post(URL, files={"file": ("foto.jpg", image_bytes(), "image/jpeg")})
    assert response.status_code == 403


def test_the_configured_timeout_reaches_the_model_call(
    make_client, app_dirs: Path, monkeypatch
) -> None:
    setup_config(app_dirs)
    seen: list[float] = []
    original = llm.complete_text

    def spy(*args, **kwargs):
        seen.append(kwargs["timeout"])
        return original(*args, **kwargs)

    monkeypatch.setattr(llm, "complete_text", spy)
    upload(
        make_client(model_replying(group_reply(NONE_OF_THESE))),
        image_bytes(),
    )

    assert seen == [7]


def test_the_test_photo_resolves_the_loaded_model_on_the_spot(make_client, app_dirs: Path) -> None:
    setup_config(app_dirs, model="")
    seen: list[httpx.Request] = []
    reply = group_reply("Evento/Natal")
    handler = fake_model_server(
        lm_studio=[lm_studio_model("carregado", "loaded")],
        chat=model_replying(reply, seen),
    )
    client = make_client(handler)

    response = upload(client, image_bytes((200, 100)))

    assert response.json()["model"] == "carregado"
    assert json.loads(seen[0].content)["model"] == "carregado"


def test_the_test_photo_answers_400_when_no_model_is_loaded(make_client, app_dirs: Path) -> None:
    setup_config(app_dirs, model="")
    client = make_client(fake_model_server(lm_studio=[lm_studio_model("a", "not-loaded")]))

    response = upload(client, image_bytes((200, 100)))

    assert response.status_code == 400
    assert "Carregue um modelo de visão no servidor" in response.json()["detail"]
