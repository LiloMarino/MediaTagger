import pytest

from conftest import ClientFactory
from helpers import BASE_URL, ORIGIN

BODY = {"key": "model.name", "value": ""}
METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]
VITE_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("host", ["evil.example", "127.0.0.1:9999", "localhost", "127.0.0.1"])
def test_foreign_host_is_refused_for_any_method(client, method: str, host: str) -> None:
    response = client.request(method, "/api/health", headers={"Host": host, **ORIGIN})
    assert response.status_code == 403


@pytest.mark.parametrize("host", ["127.0.0.1:8765", "localhost:8765"])
def test_local_hosts_pass(client, host: str) -> None:
    assert client.get("/api/health", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_mutating_request_without_origin_is_refused(client, method: str) -> None:
    assert client.request(method, "/api/config", json={}).status_code == 403


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_mutating_request_with_foreign_origin_is_refused(client, method: str) -> None:
    response = client.request(
        method, "/api/config", json={}, headers={"Origin": "http://evil.example"}
    )
    assert response.status_code == 403


def test_mutating_request_with_own_origin_reaches_the_route(client) -> None:
    assert client.patch("/api/config", json=BODY, headers=ORIGIN).status_code == 200
    localhost = {"Origin": "http://localhost:8765"}
    assert client.patch("/api/config", json=BODY, headers=localhost).status_code == 200


def test_get_without_origin_passes(client) -> None:
    assert client.get("/api/health").status_code == 200


@pytest.mark.parametrize("origin", VITE_ORIGINS)
def test_vite_origin_passes_only_in_dev_mode(
    make_client: ClientFactory, monkeypatch: pytest.MonkeyPatch, origin: str
) -> None:
    headers = {"Origin": origin}
    assert make_client().patch("/api/config", json=BODY, headers=headers).status_code == 403

    monkeypatch.setenv("MEDIATAGGER_DEV", "1")
    assert make_client().patch("/api/config", json=BODY, headers=headers).status_code == 200


def test_refusal_is_a_short_message_without_cors_headers(client) -> None:
    response = client.get("/api/health", headers={"Host": "evil.example", "Origin": BASE_URL})
    assert response.status_code == 403
    assert response.json() == {"detail": "Host não permitido."}
    assert "access-control-allow-origin" not in response.headers
