"""Cliente genérico de um servidor de modelo com a API compatível com a da OpenAI (D8)."""

import json
import time
from collections.abc import Sequence
from typing import Annotated, Any, Literal

import httpx
from pydantic import BaseModel, Field

from .media import jpeg_data_url

MODELS_TIMEOUT_SECONDS = 10.0
COMPLETION_TIMEOUT_SECONDS = 120.0

# A saída de "nenhuma destas" da D4: está no enum e é a única resposta que vale sozinha.
NONE_OF_THESE = "nenhuma destas"
MAX_SUGGESTED_TAGS = 3
CLASSIFICATION_SCHEMA_NAME = "classification"

REASON_OUTSIDE_SCHEMA = "resposta fora do esquema"
REASON_NONE_WITH_OTHER = "nenhuma destas junto com outra tag"

# De onde veio o erro: `connection` (o servidor não atendeu: conexão recusada, endereço inválido),
# `http` (respondeu com status de erro), `timeout` (não respondeu a tempo) ou `response` (atendeu
# e a resposta não vale).
LlmErrorKind = Literal["connection", "http", "timeout", "response"]
# Os tipos que, repetidos, indicam um servidor com problema.
SERVER_TROUBLE_KINDS: tuple[LlmErrorKind, ...] = ("http", "timeout")


class LlmError(Exception):
    """A chamada ao servidor do modelo falhou; a mensagem é para quem usa o app.

    `reason` é o motivo curto que a classificação guarda; `raw_text` é o que o servidor devolveu,
    quando houve resposta; `kind` diz de onde o erro veio.
    """

    def __init__(
        self,
        message: str,
        *,
        reason: str | None = None,
        raw_text: str | None = None,
        kind: LlmErrorKind = "response",
    ):
        super().__init__(message)
        self.reason = reason or message.rstrip(".")
        self.raw_text = raw_text
        self.kind: LlmErrorKind = kind


def _endpoint(base_url: str, path: str) -> str:
    return f"{base_url.strip().rstrip('/')}/{path}"


def _request(
    method: str,
    url: str,
    *,
    timeout: float,
    transport: httpx.BaseTransport | None,
    json_body: dict[str, Any] | None = None,
) -> Any:
    try:
        with httpx.Client(transport=transport, timeout=timeout) as client:
            response = client.request(method, url, json=json_body)
        response.raise_for_status()
    except httpx.TimeoutException as error:
        raise LlmError(
            f"O servidor do modelo não respondeu em {timeout:.0f} s.",
            reason="tempo esgotado",
            kind="timeout",
        ) from error
    except httpx.HTTPStatusError as error:
        status = error.response.status_code
        raise LlmError(
            f"O servidor do modelo respondeu com erro {status}.",
            reason=f"erro HTTP {status}",
            raw_text=error.response.text,
            kind="http",
        ) from error
    except httpx.InvalidURL as error:
        raise LlmError("O endereço do servidor do modelo é inválido.", kind="connection") from error
    except httpx.HTTPError as error:
        raise LlmError(
            "Não foi possível conectar ao servidor do modelo.", kind="connection"
        ) from error
    try:
        return response.json()
    except ValueError as error:
        raise LlmError(
            "O servidor do modelo devolveu uma resposta que não é JSON.",
            reason=REASON_OUTSIDE_SCHEMA,
            raw_text=response.text,
        ) from error


def list_models(base_url: str, *, transport: httpx.BaseTransport | None = None) -> list[str]:
    """Os ids dos modelos que o servidor oferece (`GET {base_url}/models`)."""
    body = _request(
        "GET",
        _endpoint(base_url, "models"),
        timeout=MODELS_TIMEOUT_SECONDS,
        transport=transport,
    )
    try:
        return [str(item["id"]) for item in body["data"]]
    except (KeyError, TypeError) as error:
        raise LlmError("A lista de modelos do servidor tem um formato inesperado.") from error


def complete_text(
    base_url: str,
    *,
    model: str,
    prompt: str,
    image_jpeg: bytes,
    schema_name: str,
    schema: dict[str, Any],
    timeout: float = COMPLETION_TIMEOUT_SECONDS,
    transport: httpx.BaseTransport | None = None,
) -> str:
    """Pergunta sobre uma imagem JPEG e devolve o texto da resposta, pedida presa ao `schema`."""
    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": jpeg_data_url(image_jpeg)}},
                ],
            }
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": schema_name, "strict": True, "schema": schema},
        },
        "temperature": 0,
    }
    body = _request(
        "POST",
        _endpoint(base_url, "chat/completions"),
        timeout=timeout,
        transport=transport,
        json_body=payload,
    )
    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as error:
        raise LlmError(
            "A resposta do modelo tem um formato inesperado.",
            reason=REASON_OUTSIDE_SCHEMA,
            raw_text=json.dumps(body, ensure_ascii=False),
        ) from error
    if not isinstance(content, str):
        raise LlmError(
            "A resposta do modelo não traz texto.",
            reason=REASON_OUTSIDE_SCHEMA,
            raw_text=json.dumps(body, ensure_ascii=False),
        )
    return content


def complete_json(
    base_url: str,
    *,
    model: str,
    prompt: str,
    image_jpeg: bytes,
    schema_name: str,
    schema: dict[str, Any],
    timeout: float = COMPLETION_TIMEOUT_SECONDS,
    transport: httpx.BaseTransport | None = None,
) -> Any:
    """Como `complete_text`, com a resposta lida como JSON."""
    content = complete_text(
        base_url,
        model=model,
        prompt=prompt,
        image_jpeg=image_jpeg,
        schema_name=schema_name,
        schema=schema,
        timeout=timeout,
        transport=transport,
    )
    try:
        return json.loads(content)
    except ValueError as error:
        raise LlmError(
            "A resposta do modelo não é um JSON.", reason=REASON_OUTSIDE_SCHEMA, raw_text=content
        ) from error


class Suggestion(BaseModel):
    kind: Literal["suggestion"]
    # Caminhos exatos da árvore (D3), ou só `NONE_OF_THESE`.
    tags: list[str]
    description: str


class Failure(BaseModel):
    kind: Literal["failure"]
    reason: str
    # O que o servidor devolveu, quando houve resposta.
    raw_text: str | None
    # De onde a falha veio: a resposta que não vale é `response`.
    error_kind: LlmErrorKind = "response"


class Classification(BaseModel):
    # Duração da chamada ao modelo, incluindo a espera por ele.
    seconds: float
    outcome: Annotated[Suggestion | Failure, Field(discriminator="kind")]


def classification_schema(tag_paths: Sequence[str]) -> dict[str, Any]:
    """O JSON Schema da resposta: de 1 a 3 itens do enum, e a descrição em texto livre."""
    return {
        "type": "object",
        "properties": {
            "tags": {
                "type": "array",
                "items": {"type": "string", "enum": [*tag_paths, NONE_OF_THESE]},
                "minItems": 1,
                "maxItems": MAX_SUGGESTED_TAGS,
            },
            "descricao": {"type": "string"},
        },
        "required": ["tags", "descricao"],
        "additionalProperties": False,
    }


def classification_message(prompt: str, tag_paths: Sequence[str]) -> str:
    """O prompt da configuração, seguido da lista de tags, uma por linha."""
    return f"{prompt.strip()}\n\nTags:\n" + "\n".join(tag_paths)


def _outside_schema(raw_text: str) -> Failure:
    return Failure(kind="failure", reason=REASON_OUTSIDE_SCHEMA, raw_text=raw_text)


def validate_answer(text: str, tag_paths: Sequence[str]) -> Suggestion | Failure:
    """Confere a resposta contra o esquema, mesmo que o servidor tenha ignorado o enum."""
    try:
        answer = json.loads(text)
    except ValueError:
        return _outside_schema(text)
    if not isinstance(answer, dict):
        return _outside_schema(text)
    tags, description = answer.get("tags"), answer.get("descricao")
    if not isinstance(tags, list) or not isinstance(description, str):
        return _outside_schema(text)
    allowed = {*tag_paths, NONE_OF_THESE}
    if not all(isinstance(tag, str) and tag in allowed for tag in tags):
        return _outside_schema(text)

    # Tag repetida conta uma vez; a ordem da resposta fica.
    unique_tags = list(dict.fromkeys(tags))
    if not 1 <= len(unique_tags) <= MAX_SUGGESTED_TAGS:
        return _outside_schema(text)
    if NONE_OF_THESE in unique_tags and len(unique_tags) > 1:
        return Failure(kind="failure", reason=REASON_NONE_WITH_OTHER, raw_text=text)
    return Suggestion(kind="suggestion", tags=unique_tags, description=description.strip())


def classify_image(
    base_url: str,
    *,
    model: str,
    prompt: str,
    tag_paths: Sequence[str],
    image_jpeg: bytes,
    timeout: float,
    transport: httpx.BaseTransport | None = None,
) -> Classification:
    """Uma mídia por chamada. Falha do servidor ou da resposta é um resultado, não uma exceção."""
    started = time.monotonic()
    outcome: Suggestion | Failure
    try:
        text = complete_text(
            base_url,
            model=model,
            prompt=classification_message(prompt, tag_paths),
            image_jpeg=image_jpeg,
            schema_name=CLASSIFICATION_SCHEMA_NAME,
            schema=classification_schema(tag_paths),
            timeout=timeout,
            transport=transport,
        )
        outcome = validate_answer(text, tag_paths)
    except LlmError as error:
        outcome = Failure(
            kind="failure", reason=error.reason, raw_text=error.raw_text, error_kind=error.kind
        )
    return Classification(seconds=time.monotonic() - started, outcome=outcome)
