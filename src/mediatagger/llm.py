"""Cliente genérico de um servidor de modelo com a API compatível com a da OpenAI (D8)."""

import base64
import json
from typing import Any

import httpx

MODELS_TIMEOUT_SECONDS = 10.0
COMPLETION_TIMEOUT_SECONDS = 120.0


class LlmError(Exception):
    """A chamada ao servidor do modelo falhou; a mensagem é para quem usa o app."""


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
        return response.json()
    except httpx.TimeoutException as error:
        raise LlmError(f"O servidor do modelo não respondeu em {timeout:.0f} s.") from error
    except httpx.HTTPStatusError as error:
        status = error.response.status_code
        raise LlmError(f"O servidor do modelo respondeu com erro {status}.") from error
    except httpx.InvalidURL as error:
        raise LlmError("O endereço do servidor do modelo é inválido.") from error
    except httpx.HTTPError as error:
        raise LlmError("Não foi possível conectar ao servidor do modelo.") from error
    except ValueError as error:
        raise LlmError("O servidor do modelo devolveu uma resposta que não é JSON.") from error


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
    """Pergunta sobre uma imagem JPEG e devolve a resposta lida como JSON, presa ao `schema`."""
    image_url = "data:image/jpeg;base64," + base64.b64encode(image_jpeg).decode("ascii")
    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": image_url}},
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
        raise LlmError("A resposta do modelo tem um formato inesperado.") from error
    try:
        return json.loads(content)
    except (TypeError, ValueError) as error:
        raise LlmError("A resposta do modelo não é um JSON.") from error
