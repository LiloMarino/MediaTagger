import json

import httpx
import pytest

from mediatagger import llm
from mediatagger.llm import NONE_OF_THESE, Classification, Failure, Suggestion

TAGS = ["Evento/Natal", "Conteúdo/Comida", "Biblioteca/2024"]


def answer(tags: list[str], description: str = "Uma foto.") -> str:
    return json.dumps({"tags": tags, "descricao": description}, ensure_ascii=False)


def completion(content: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def classify(handler, *, tags: list[str] = TAGS) -> Classification:
    return llm.classify_image(
        "http://modelo.test/v1",
        model="um-modelo",
        prompt="Escolha as tags.",
        tag_paths=tags,
        image_jpeg=b"jpeg",
        timeout=5,
        transport=httpx.MockTransport(handler),
    )


def classify_answer(content: str) -> Classification:
    return classify(lambda request: completion(content))


# --- o corpo da chamada ---------------------------------------------------------------------


def test_the_request_body_carries_the_enum_the_image_and_temperature_zero() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return completion(answer(["Evento/Natal"]))

    classify(handler)

    (request,) = seen
    assert request.url.path == "/v1/chat/completions"
    body = json.loads(request.content)
    assert body["model"] == "um-modelo"
    assert body["temperature"] == 0

    json_schema = body["response_format"]["json_schema"]
    assert body["response_format"]["type"] == "json_schema"
    assert json_schema["strict"] is True
    schema = json_schema["schema"]
    assert schema["properties"]["tags"]["items"]["enum"] == [*TAGS, NONE_OF_THESE]
    assert schema["properties"]["tags"]["minItems"] == 1
    assert schema["properties"]["tags"]["maxItems"] == 3
    assert schema["properties"]["descricao"] == {"type": "string"}
    assert schema["required"] == ["tags", "descricao"]
    assert schema["additionalProperties"] is False

    (message,) = body["messages"]
    text, image = message["content"]
    assert image["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert text["text"].startswith("Escolha as tags.")


def test_the_message_lists_the_tags_one_per_line_after_the_prompt() -> None:
    message = llm.classification_message("Escolha as tags.", TAGS)
    assert message == "Escolha as tags.\n\nTags:\n" + "\n".join(TAGS)


def test_the_enum_with_an_empty_tree_is_only_none_of_these() -> None:
    schema = llm.classification_schema([])
    assert schema["properties"]["tags"]["items"]["enum"] == [NONE_OF_THESE]


# --- a validação local ----------------------------------------------------------------------


def test_a_valid_answer_is_a_suggestion() -> None:
    result = classify_answer(answer(["Evento/Natal", "Conteúdo/Comida"], " Ceia de Natal. "))

    assert result.seconds >= 0
    assert result.outcome == Suggestion(
        kind="suggestion", tags=["Evento/Natal", "Conteúdo/Comida"], description="Ceia de Natal."
    )


def test_none_of_these_alone_is_valid() -> None:
    outcome = classify_answer(answer([NONE_OF_THESE])).outcome
    assert isinstance(outcome, Suggestion)
    assert outcome.tags == [NONE_OF_THESE]


def test_a_repeated_tag_counts_once() -> None:
    outcome = classify_answer(answer(["Evento/Natal", "Evento/Natal"])).outcome
    assert isinstance(outcome, Suggestion)
    assert outcome.tags == ["Evento/Natal"]


def test_repeated_tags_below_the_limit_after_deduplication_are_valid() -> None:
    outcome = classify_answer(answer(["Evento/Natal"] * 4)).outcome
    assert isinstance(outcome, Suggestion)
    assert outcome.tags == ["Evento/Natal"]


def failure_of(content: str) -> Failure:
    outcome = classify_answer(content).outcome
    assert isinstance(outcome, Failure)
    return outcome


def test_a_tag_outside_the_enum_is_a_failure_with_the_raw_text() -> None:
    content = answer(["Evento/Aniversário"])
    failure = failure_of(content)
    assert failure.reason == "resposta fora do esquema"
    assert failure.raw_text == content


def test_four_tags_are_a_failure() -> None:
    four = [*TAGS, NONE_OF_THESE]
    assert failure_of(answer(four)).reason == "resposta fora do esquema"


def test_an_empty_list_is_a_failure() -> None:
    assert failure_of(answer([])).reason == "resposta fora do esquema"


def test_none_of_these_with_another_tag_is_a_failure() -> None:
    content = answer(["Evento/Natal", NONE_OF_THESE])
    failure = failure_of(content)
    assert failure.reason == "nenhuma destas junto com outra tag"
    assert failure.raw_text == content


@pytest.mark.parametrize(
    "content",
    [
        "isto não é JSON {",
        "",
        json.dumps(["Evento/Natal"]),
        json.dumps({"tags": ["Evento/Natal"]}),
        json.dumps({"descricao": "Uma foto."}),
        json.dumps({"tags": "Evento/Natal", "descricao": "Uma foto."}),
        json.dumps({"tags": [1], "descricao": "Uma foto."}),
        json.dumps({"tags": ["Evento/Natal"], "descricao": None}),
    ],
)
def test_a_broken_or_incomplete_json_is_a_failure_with_the_raw_text(content: str) -> None:
    failure = failure_of(content)
    assert failure.reason == "resposta fora do esquema"
    assert failure.raw_text == content


# --- falha do servidor ----------------------------------------------------------------------


def test_an_http_error_is_a_failure_with_the_status_and_the_body() -> None:
    result = classify(lambda request: httpx.Response(500, text="falha interna"))

    assert result.outcome == Failure(
        kind="failure", reason="erro HTTP 500", raw_text="falha interna", error_kind="http"
    )


def test_a_timeout_is_a_failure() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("demorou", request=request)

    result = classify(handler)

    assert result.outcome == Failure(
        kind="failure", reason="tempo esgotado", raw_text=None, error_kind="timeout"
    )


def test_a_connection_error_is_a_failure_not_an_exception() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("recusada", request=request)

    outcome = classify(handler).outcome

    assert isinstance(outcome, Failure)
    assert outcome.raw_text is None
    assert outcome.error_kind == "connection"


def test_a_body_that_is_not_json_keeps_the_raw_text() -> None:
    result = classify(lambda request: httpx.Response(200, text="<html>oi</html>"))

    assert result.outcome == Failure(
        kind="failure", reason="resposta fora do esquema", raw_text="<html>oi</html>"
    )


def test_a_response_without_choices_is_outside_the_schema() -> None:
    outcome = classify(lambda request: httpx.Response(200, json={"choices": []})).outcome
    assert isinstance(outcome, Failure)
    assert outcome.reason == "resposta fora do esquema"
    assert outcome.raw_text == '{"choices": []}'
