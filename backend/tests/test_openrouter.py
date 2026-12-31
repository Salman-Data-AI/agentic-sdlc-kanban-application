import asyncio
import json
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.ai import card_tools
from app.main import create_app
from app.openrouter import (
    OPENROUTER_API_URL,
    OPENROUTER_MODEL,
    OpenRouterConfigurationError,
    OpenRouterProviderError,
    OpenRouterTimeoutError,
    complete_chat,
    complete_text,
)


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    app = create_app(frontend_dir=None, database_path=tmp_path / "kanban.sqlite3")
    with TestClient(app) as test_client:
        yield test_client


def sign_in(client: TestClient) -> None:
    response = client.post(
        "/api/auth/login",
        json={"username": "user", "password": "password"},
    )
    assert response.status_code == 200


def test_complete_text_sends_model_prompt_and_server_key() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == OPENROUTER_API_URL
        assert request.headers["Authorization"] == "Bearer test-key"
        body = json.loads(request.content)
        assert body["model"] == OPENROUTER_MODEL
        assert body["messages"] == [{"role": "user", "content": "2 + 2"}]
        assert body["model"].endswith(":free")
        assert body["max_tokens"] == 512
        return httpx.Response(
            200,
            json={"choices": [{"finish_reason": "stop", "message": {"content": "4"}}]},
        )

    result = asyncio.run(
        complete_text(
            "2 + 2",
            api_key="test-key",
            transport=httpx.MockTransport(respond),
        )
    )

    assert result == "4"


def test_chat_uses_free_tool_endpoint_and_accepts_null_content() -> None:
    tools = card_tools()
    call = {"type": "function", "function": {"name": "move_card", "arguments": "{}"}}

    def respond(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["tools"] == tools
        assert "response_format" not in body and "models" not in body
        assert body["model"].endswith(":free")
        assert body["provider"] == {
            "require_parameters": True,
            "max_price": {"prompt": 0, "completion": 0, "request": 0},
        }
        return httpx.Response(200, json={"choices": [{
            "finish_reason": "tool_calls",
            "message": {"content": None, "tool_calls": [call]},
        }]})

    result = asyncio.run(complete_chat(
        [{"role": "user", "content": "Move a card."}],
        tools=tools, api_key="test-key", transport=httpx.MockTransport(respond),
    ))
    assert result.tool_calls[0].function.name == "move_card"


def test_complete_text_reports_provider_errors_without_response_body() -> None:
    def respond(_: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="provider detail must not be exposed")

    with pytest.raises(OpenRouterProviderError, match="HTTP 429") as error:
        asyncio.run(
            complete_text(
                "2 + 2",
                api_key="test-key",
                transport=httpx.MockTransport(respond),
            )
        )

    assert error.value.status_code == 429
    assert "provider detail" not in str(error.value)
    assert "test-key" not in str(error.value)


def test_complete_text_reports_timeouts() -> None:
    def timeout(_: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("request timed out")

    with pytest.raises(OpenRouterTimeoutError, match="timed out"):
        asyncio.run(
            complete_text(
                "2 + 2",
                api_key="test-key",
                transport=httpx.MockTransport(timeout),
            )
        )


def test_complete_text_reports_transport_error_type() -> None:
    def fail(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection failed")

    with pytest.raises(OpenRouterProviderError, match="ConnectError"):
        asyncio.run(
            complete_text(
                "2 + 2",
                api_key="test-key",
                transport=httpx.MockTransport(fail),
            )
        )


def test_complete_text_rejects_malformed_provider_responses() -> None:
    def respond(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": []})

    with pytest.raises(OpenRouterProviderError, match="invalid response"):
        asyncio.run(
            complete_text(
                "2 + 2",
                api_key="test-key",
                transport=httpx.MockTransport(respond),
            )
        )


def test_complete_text_reports_responses_truncated_by_token_limit() -> None:
    def respond(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "length",
                        "message": {"content": None},
                    }
                ]
            },
        )

    with pytest.raises(OpenRouterProviderError, match="token limit"):
        asyncio.run(
            complete_text(
                "2 + 2",
                api_key="test-key",
                transport=httpx.MockTransport(respond),
            )
        )


def test_complete_text_requires_runtime_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)

    with pytest.raises(OpenRouterConfigurationError, match="not configured"):
        asyncio.run(complete_text("2 + 2"))


def test_connectivity_requires_sign_in_and_returns_model_answer(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def complete(_: str) -> str:
        return " 4 \n"

    monkeypatch.setattr(main_module, "complete_text", complete)

    assert client.post("/api/ai/connectivity").status_code == 401
    sign_in(client)
    response = client.post("/api/ai/connectivity")

    assert response.status_code == 200
    assert response.json() == {"answer": "4"}


@pytest.mark.parametrize(
    ("error", "expected_status"),
    [
        (OpenRouterConfigurationError("missing key"), 503),
        (OpenRouterTimeoutError("timeout"), 504),
        (OpenRouterProviderError("provider failed", status_code=402), 502),
        (OpenRouterProviderError("busy", status_code=429), 429),
    ],
)
def test_connectivity_surfaces_provider_failures(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    expected_status: int,
) -> None:
    async def fail(_: str) -> str:
        raise error

    monkeypatch.setattr(main_module, "complete_text", fail)
    sign_in(client)
    response = client.post("/api/ai/connectivity")

    assert response.status_code == expected_status
    assert response.json()["detail"]
    assert "Bearer " not in response.text
    if expected_status == 429:
        assert "rate limited" in response.json()["detail"]
    elif isinstance(error, OpenRouterProviderError):
        assert "HTTP 402" in response.json()["detail"]



@pytest.mark.parametrize("reason", ["length", "error", "content_filter"])
def test_incomplete_tool_batches_are_never_accepted(reason: str) -> None:
    def respond(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{
            "finish_reason": reason,
            "message": {"tool_calls": [{
                "type": "function",
                "function": {"name": "create_card", "arguments": "{}"},
            }]},
        }]})

    with pytest.raises(OpenRouterProviderError):
        asyncio.run(complete_chat(
            [{"role": "user", "content": "Create two cards."}],
            tools=card_tools(), api_key="test-key", transport=httpx.MockTransport(respond),
        ))
