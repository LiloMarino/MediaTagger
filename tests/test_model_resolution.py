import httpx
import pytest

from backend import llm
from backend.config import AppConfig, ModelConfig, save_config
from helpers import fake_model_server, lm_studio_model

BASE_URL = "http://modelo.test/v1"


def resolve(handler, pinned: str = "") -> llm.ResolvedModel:
    return llm.resolve_model(BASE_URL, pinned, transport=httpx.MockTransport(handler))


def test_lm_studio_picks_the_first_loaded_model_among_several() -> None:
    handler = fake_model_server(
        listed=["a", "b", "c"],
        lm_studio=[
            lm_studio_model("a", "not-loaded"),
            lm_studio_model("b", "loaded"),
            lm_studio_model("c", "loaded"),
        ],
    )
    assert resolve(handler) == llm.ResolvedModel(name="b", source="loaded")


def test_lm_studio_skips_a_loaded_embeddings_model() -> None:
    handler = fake_model_server(
        lm_studio=[
            lm_studio_model("embed", "loaded", "embeddings"),
            lm_studio_model("visao", "loaded"),
        ]
    )
    assert resolve(handler).name == "visao"


def test_lm_studio_without_a_loaded_model_is_a_clear_error_and_does_not_pick_a_listed_one() -> None:
    handler = fake_model_server(
        listed=["a", "b"],
        lm_studio=[lm_studio_model("a", "not-loaded"), lm_studio_model("b", "not-loaded")],
    )
    with pytest.raises(llm.LlmError, match="Carregue um modelo de visão no servidor") as error:
        resolve(handler)
    assert str(error.value) == llm.NO_MODEL_LOADED_MESSAGE


def test_a_server_without_the_lm_studio_route_uses_the_first_listed_model() -> None:
    seen: list[httpx.Request] = []
    handler = fake_model_server(listed=["primeiro", "segundo"], requests=seen)
    assert resolve(handler) == llm.ResolvedModel(name="primeiro", source="loaded")
    assert [request.url.path for request in seen] == ["/api/v0/models", "/v1/models"]


def test_a_server_whose_route_has_no_state_field_uses_the_first_listed_model() -> None:
    handler = fake_model_server(
        listed=["primeiro", "segundo"], lm_studio=[{"id": "outro"}, {"id": "mais"}]
    )
    assert resolve(handler).name == "primeiro"


def test_an_empty_list_is_a_clear_error() -> None:
    with pytest.raises(llm.LlmError, match="Carregue um modelo de visão no servidor") as error:
        resolve(fake_model_server(listed=[]))
    assert str(error.value) == llm.NO_MODEL_LISTED_MESSAGE


def test_a_pinned_name_is_used_without_asking_the_server() -> None:
    seen: list[httpx.Request] = []
    handler = fake_model_server(lm_studio=[lm_studio_model("carregado", "loaded")], requests=seen)
    assert resolve(handler, " fixado ") == llm.ResolvedModel(name="fixado", source="pinned")
    assert seen == []


def test_a_server_that_is_down_is_the_same_connection_error_as_everywhere() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("recusado", request=request)

    with pytest.raises(llm.LlmError) as error:
        resolve(refuse)
    assert error.value.kind == "connection"


def test_the_lm_studio_route_lives_at_the_server_root_whatever_the_base_url_ends_with() -> None:
    seen: list[httpx.Request] = []
    handler = fake_model_server(lm_studio=[lm_studio_model("a", "loaded")], requests=seen)
    llm.resolve_model("http://modelo.test:1234/v1/", "", transport=httpx.MockTransport(handler))
    assert str(seen[0].url) == "http://modelo.test:1234/api/v0/models"


# --- a rota que a tela consulta -------------------------------------------------------------


def test_the_route_reports_the_loaded_model_and_the_pinned_one(make_client, app_dirs) -> None:
    handler = fake_model_server(lm_studio=[lm_studio_model("carregado", "loaded")])
    client = make_client(handler)
    save_config(AppConfig(model=ModelConfig(base_url=BASE_URL, name="")))
    assert client.get("/api/model").json() == {"name": "carregado", "source": "loaded"}

    save_config(AppConfig(model=ModelConfig(base_url=BASE_URL, name="fixado")))
    assert client.get("/api/model").json() == {"name": "fixado", "source": "pinned"}


def test_the_route_answers_400_with_what_to_do_when_no_model_is_loaded(
    make_client, app_dirs
) -> None:
    client = make_client(fake_model_server(lm_studio=[lm_studio_model("a", "not-loaded")]))
    save_config(AppConfig(model=ModelConfig(base_url=BASE_URL, name="")))
    response = client.get("/api/model")
    assert response.status_code == 400
    assert response.json()["detail"] == llm.NO_MODEL_LOADED_MESSAGE
