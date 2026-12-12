import base64
import io
import json
from pathlib import Path

import httpx
from PIL import Image

from backend import llm
from backend.config import AppConfig, DigikamConfig, ModelConfig, save_config
from backend.llm import NONE_OF_THESE
from helpers import (
    ORIGIN,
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
        path = str(db)
    save_config(
        AppConfig(
            digikam=DigikamConfig(database=path),
            model=ModelConfig(
                base_url="http://modelo.test/v1",
                name=model,
                max_side=64,
                prompt="Escolha as tags.",
                timeout_seconds=7,
            ),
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


def test_classifies_the_uploaded_photo(make_client, app_dirs: Path) -> None:
    setup_config(app_dirs)
    seen: list[httpx.Request] = []
    reply = json.dumps({"tags": ["Evento/Natal"], "descricao": "Uma ceia."})
    client = make_client(model_replying(reply, seen))

    response = upload(client, image_bytes((200, 100), orientation=6))

    assert response.status_code == 200
    body = response.json()
    assert body["model"] == "um-modelo"
    assert body["preview"].startswith("data:image/jpeg;base64,")
    assert body["classification"]["seconds"] >= 0
    assert body["classification"]["outcome"] == {
        "kind": "suggestion",
        "tags": ["Evento/Natal"],
        "description": "Uma ceia.",
    }

    sent = json.loads(seen[0].content)
    enum = sent["response_format"]["json_schema"]["schema"]["properties"]["tags"]["items"]["enum"]
    assert enum == ["Evento", "Evento/Natal", "Conteúdo", "Conteúdo/Comida", NONE_OF_THESE]
    sent_text = sent["messages"][0]["content"][0]["text"]
    assert sent_text.startswith("Escolha as tags.\n\nTags:\n")


def test_the_preview_is_the_reduced_and_oriented_image(make_client, app_dirs: Path) -> None:
    setup_config(app_dirs)
    client = make_client(model_replying(json.dumps({"tags": [NONE_OF_THESE], "descricao": ""})))

    body = upload(client, image_bytes((400, 200), orientation=6)).json()

    jpeg = base64.b64decode(body["preview"].split(",", 1)[1])
    assert Image.open(io.BytesIO(jpeg)).size == (32, 64)


def test_a_model_failure_is_a_result_not_an_error(make_client, app_dirs: Path) -> None:
    setup_config(app_dirs)
    client = make_client(lambda request: httpx.Response(500, text="quebrou"))

    response = upload(client, image_bytes())

    assert response.status_code == 200
    assert response.json()["classification"]["outcome"] == {
        "kind": "failure",
        "reason": "erro HTTP 500",
        "raw_text": "quebrou",
        "error_kind": "http",
    }


def test_the_tag_list_is_read_again_on_every_call(make_client, app_dirs: Path) -> None:
    setup_config(app_dirs)
    seen: list[httpx.Request] = []
    client = make_client(
        model_replying(json.dumps({"tags": [NONE_OF_THESE], "descricao": ""}), seen)
    )
    upload(client, image_bytes())

    database = app_dirs / "banco" / "digikam4.db"
    with digikam_connection(database) as connection:
        add_tag(connection, 5, 1, "Aniversário")
    upload(client, image_bytes())

    def enum_of(request: httpx.Request) -> list[str]:
        schema = json.loads(request.content)["response_format"]["json_schema"]["schema"]
        return schema["properties"]["tags"]["items"]["enum"]

    assert "Evento/Aniversário" not in enum_of(seen[0])
    assert "Evento/Aniversário" in enum_of(seen[1])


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
        make_client(model_replying(json.dumps({"tags": [NONE_OF_THESE], "descricao": ""}))),
        image_bytes(),
    )

    assert seen == [7]


def test_the_test_photo_resolves_the_loaded_model_on_the_spot(make_client, app_dirs: Path) -> None:
    setup_config(app_dirs, model="")
    seen: list[httpx.Request] = []
    reply = json.dumps({"tags": ["Evento/Natal"], "descricao": "Uma ceia."})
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
