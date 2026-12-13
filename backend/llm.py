"""Cliente genérico de um servidor de modelo com a API compatível com a da OpenAI (D8)."""

import json
from typing import Any, Literal

import httpx
from pydantic import BaseModel

from .media import jpeg_data_url

MODELS_TIMEOUT_SECONDS = 10.0
COMPLETION_TIMEOUT_SECONDS = 120.0

# A saída de "nenhuma destas" da D4: está no enum e é a única resposta que vale sozinha.
NONE_OF_THESE = "nenhuma destas"

REASON_OUTSIDE_SCHEMA = "resposta fora do esquema"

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


# De onde vem o modelo em uso: `loaded` é o que o servidor tem carregado; `pinned`, o nome fixado
# na configuração.
ModelSource = Literal["loaded", "pinned"]
MODEL_SOURCE_LABELS: dict[ModelSource, str] = {
    "loaded": "carregado no servidor",
    "pinned": "fixado na configuração",
}
NO_MODEL_LOADED_MESSAGE = (
    "O servidor do modelo não tem nenhum modelo carregado. "
    "Carregue um modelo de visão no servidor e tente de novo."
)
NO_MODEL_LISTED_MESSAGE = (
    "O servidor do modelo não lista nenhum modelo. "
    "Carregue um modelo de visão no servidor e tente de novo."
)
# O modelo de embeddings, quando carregado, não responde a chat: não vale como o modelo em uso.
EMBEDDINGS_TYPE = "embeddings"


class ResolvedModel(BaseModel):
    name: str
    source: ModelSource


def _lm_studio_entries(
    base_url: str, transport: httpx.BaseTransport | None
) -> list[dict[str, Any]] | None:
    """Os modelos de `GET /api/v0/models` do LM Studio, que dizem o `state` de cada um. `None` é
    um servidor sem essa rota ou sem esse campo; servidor fora do ar segue como erro."""
    root = base_url.strip().rstrip("/").removesuffix("/v1")
    try:
        body = _request(
            "GET",
            _endpoint(root, "api/v0/models"),
            timeout=MODELS_TIMEOUT_SECONDS,
            transport=transport,
        )
    except LlmError as error:
        if error.kind in ("connection", "timeout"):
            raise
        return None
    data = body.get("data") if isinstance(body, dict) else None
    if not isinstance(data, list):
        return None
    entries = [entry for entry in data if isinstance(entry, dict) and "id" in entry]
    if not any("state" in entry for entry in entries):
        return None
    return entries


def resolve_model(
    base_url: str, pinned_name: str, *, transport: httpx.BaseTransport | None = None
) -> ResolvedModel:
    """O modelo que a chamada usa: o nome fixado na configuração ou, com o nome vazio, o que o
    servidor tem carregado. O LM Studio diz o estado de cada modelo em `/api/v0/models`; os outros
    servidores (Ollama, llama-server) valem pelo primeiro de `/v1/models`."""
    pinned = pinned_name.strip()
    if pinned:
        return ResolvedModel(name=pinned, source="pinned")

    entries = _lm_studio_entries(base_url, transport)
    if entries is not None:
        for entry in entries:
            if entry.get("state") == "loaded" and entry.get("type") != EMBEDDINGS_TYPE:
                return ResolvedModel(name=str(entry["id"]), source="loaded")
        raise LlmError(NO_MODEL_LOADED_MESSAGE)

    names = list_models(base_url, transport=transport)
    if not names:
        raise LlmError(NO_MODEL_LISTED_MESSAGE)
    return ResolvedModel(name=names[0], source="loaded")


def first_embedding_model(
    base_url: str, *, transport: httpx.BaseTransport | None = None
) -> str | None:
    """O primeiro modelo de embedding que o servidor lista; `None` quando não há nenhum ou o
    servidor não diz o tipo de cada modelo (só o LM Studio diz, em `/api/v0/models`)."""
    try:
        entries = _lm_studio_entries(base_url, transport)
    except LlmError:
        return None
    for entry in entries or ():
        if entry.get("type") == EMBEDDINGS_TYPE:
            return str(entry["id"])
    return None


def embed_texts(
    base_url: str,
    *,
    model: str,
    texts: list[str],
    timeout: float = MODELS_TIMEOUT_SECONDS,
    transport: httpx.BaseTransport | None = None,
) -> list[list[float]]:
    """Um vetor para cada texto, na ordem dada (`POST {base_url}/embeddings`)."""
    body = _request(
        "POST",
        _endpoint(base_url, "embeddings"),
        timeout=timeout,
        transport=transport,
        json_body={"model": model, "input": texts},
    )
    try:
        vectors = [[float(value) for value in item["embedding"]] for item in body["data"]]
    except (KeyError, TypeError, ValueError) as error:
        raise LlmError(
            "A resposta de embeddings do servidor tem um formato inesperado.",
            reason=REASON_OUTSIDE_SCHEMA,
            raw_text=json.dumps(body, ensure_ascii=False),
        ) from error
    if len(vectors) != len(texts):
        raise LlmError(
            "O servidor devolveu um número de vetores diferente do de textos.",
            reason=REASON_OUTSIDE_SCHEMA,
        )
    return vectors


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


class Failure(BaseModel):
    kind: Literal["failure"]
    reason: str
    # O que o servidor devolveu, quando houve resposta.
    raw_text: str | None
    # De onde a falha veio: a resposta que não vale é `response`.
    error_kind: LlmErrorKind = "response"
