import json

import httpx
import pytest

from backend import llm

SCHEMA = {"type": "object", "properties": {"tag": {"type": "string"}}}


def completion(content: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def complete(handler) -> str:
    return llm.complete_text(
        "http://modelo.test/v1",
        model="um-modelo",
        prompt="Escolha a tag.",
        image_jpeg=b"jpeg",
        schema_name="teste",
        schema=SCHEMA,
        timeout=5,
        transport=httpx.MockTransport(handler),
    )


def error_of(handler) -> llm.LlmError:
    with pytest.raises(llm.LlmError) as error:
        complete(handler)
    return error.value


# --- o corpo da chamada ---------------------------------------------------------------------


def test_the_request_body_carries_the_schema_the_image_and_temperature_zero() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return completion("{}")

    assert complete(handler) == "{}"

    (request,) = seen
    assert request.url.path == "/v1/chat/completions"
    body = json.loads(request.content)
    assert body["model"] == "um-modelo"
    assert body["temperature"] == 0

    json_schema = body["response_format"]["json_schema"]
    assert body["response_format"]["type"] == "json_schema"
    assert json_schema["name"] == "teste"
    assert json_schema["strict"] is True
    assert json_schema["schema"] == SCHEMA

    (message,) = body["messages"]
    text, image = message["content"]
    assert image["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert text["text"] == "Escolha a tag."


# --- falha do servidor ----------------------------------------------------------------------


def test_an_http_error_carries_the_status_and_the_body() -> None:
    error = error_of(lambda request: httpx.Response(500, text="falha interna"))

    assert (error.reason, error.raw_text, error.kind) == ("erro HTTP 500", "falha interna", "http")


def test_a_timeout_has_no_text() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("demorou", request=request)

    error = error_of(handler)

    assert (error.reason, error.raw_text, error.kind) == ("tempo esgotado", None, "timeout")


def test_a_connection_error_has_no_text() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("recusada", request=request)

    error = error_of(handler)

    assert error.raw_text is None
    assert error.kind == "connection"


def test_a_response_without_choices_is_outside_the_schema() -> None:
    error = error_of(lambda request: httpx.Response(200, json={"choices": []}))

    assert error.reason == "resposta fora do esquema"
    assert error.raw_text == '{"choices": []}'
    assert error.kind == "response"


def test_complete_json_keeps_the_raw_text_of_a_broken_json() -> None:
    with pytest.raises(llm.LlmError) as error:
        llm.complete_json(
            "http://modelo.test/v1",
            model="um-modelo",
            prompt="Escolha a tag.",
            image_jpeg=b"jpeg",
            schema_name="teste",
            schema=SCHEMA,
            timeout=5,
            transport=httpx.MockTransport(lambda request: completion("<html>oi</html>")),
        )

    assert error.value.reason == "resposta fora do esquema"
    assert error.value.raw_text == "<html>oi</html>"
