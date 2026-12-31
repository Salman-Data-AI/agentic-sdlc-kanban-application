import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.database import database_connection
from app.main import create_app
from app.openrouter import AssistantMessage, OpenRouterMessage, OpenRouterProviderError


@pytest.fixture
def database_path(tmp_path: Path) -> Path:
    return tmp_path / "kanban.sqlite3"


@pytest.fixture
def client(database_path: Path) -> Iterator[TestClient]:
    app = create_app(frontend_dir=None, database_path=database_path)
    with TestClient(app) as test_client:
        yield test_client


def sign_in(client: TestClient) -> None:
    response = client.post(
        "/api/auth/login",
        json={"username": "user", "password": "password"},
    )
    assert response.status_code == 200


def install_model_response(
    monkeypatch: pytest.MonkeyPatch,
    content: AssistantMessage,
    captured: dict[str, Any] | None = None,
) -> None:
    async def complete(
        messages: list[OpenRouterMessage],
        *,
        tools: list[dict[str, object]],
        max_tokens: int,
    ) -> AssistantMessage:
        if captured is not None:
            captured["messages"] = messages
            captured["tools"] = tools
            captured["max_tokens"] = max_tokens
        return content

    monkeypatch.setattr(main_module, "complete_chat", complete)


def test_chat_answers_with_board_and_history_without_exposing_other_boards(
    client: TestClient,
    database_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sign_in(client)
    board = client.get("/api/board").json()
    with database_connection(database_path) as connection:
        connection.execute(
            "INSERT INTO users (id, username) VALUES (?, ?)",
            ("user-2", "second"),
        )
        connection.execute(
            "INSERT INTO boards (id, user_id) VALUES (?, ?)",
            ("board-2", "user-2"),
        )
        connection.execute(
            """
            INSERT INTO board_columns (board_id, id, title, position)
            VALUES (?, ?, ?, ?)
            """,
            ("board-2", "private-column", "Private board", 0),
        )
        connection.execute(
            """
            INSERT INTO cards
                (board_id, id, column_id, title, details, position)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                "board-2",
                "private-card",
                "private-column",
                "Second user's private card",
                "Private notes",
                0,
            ),
        )

    captured: dict[str, Any] = {}
    install_model_response(
        monkeypatch,
        AssistantMessage(content="Two cards are in Backlog."),
        captured,
    )
    response = client.post(
        "/api/ai/chat",
        json={
            "message": "How many cards are in Backlog?",
            "history": [
                {"role": "user", "content": "I am reviewing the board."},
                {"role": "assistant", "content": "What would you like to know?"},
            ],
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "answer": "Two cards are in Backlog.",
        "board": board,
    }
    messages = captured["messages"]
    assert messages[0]["role"] == "system"
    assert "Align roadmap themes" in messages[0]["content"]
    assert "Second user's private card" not in messages[0]["content"]
    assert "8 cards total (Backlog: 2, Discovery: 1, In Progress: 2, Review: 1, Done: 2)" in messages[0]["content"]
    assert "plain text" in messages[0]["content"]
    assert messages[1:] == [
        {"role": "user", "content": "I am reviewing the board."},
        {"role": "assistant", "content": "What would you like to know?"},
        {"role": "user", "content": "How many cards are in Backlog?"},
    ]
    assert [tool["function"]["name"] for tool in captured["tools"]] == [
        "create_card", "edit_card", "move_card"
    ]
    assert captured["max_tokens"] == 2048


def test_status_question_accepts_plain_text_in_one_call(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    sign_in(client)
    before = client.get("/api/board").json()
    complete = AsyncMock(return_value=AssistantMessage(content="Two tasks are done."))
    monkeypatch.setattr(main_module, "complete_chat", complete)
    response = client.post("/api/ai/chat", json={
        "message": "what's the current status of the project. Be concise in your answer."
    })
    assert response.json() == {"answer": "Two tasks are done.", "board": before}
    complete.assert_awaited_once()


def calls(*changes: dict) -> AssistantMessage:
    return AssistantMessage.model_validate({
        "tool_calls": [
            {"type": "function", "function": {
                "name": change["operation"] + "_card",
                "arguments": json.dumps({k: v for k, v in change.items() if k != "operation"}),
            }}
            for change in changes
        ]
    })


def test_invalid_arguments_regenerate_the_whole_batch_before_writing(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    sign_in(client)
    before = client.get("/api/board").json()
    create = {"operation": "create", "columnId": "col-backlog", "title": "Test login"}
    valid = {**create, "details": ""}
    complete = AsyncMock(side_effect=[calls(valid, create), calls(valid, {**valid, "title": "Draft FAQ"})])
    monkeypatch.setattr(main_module, "complete_chat", complete)

    response = client.post("/api/ai/chat", json={"message": "Create Test login and Draft FAQ."})
    assert response.status_code == 200
    assert complete.await_count == 2
    saved = client.get("/api/board").json()
    assert len(saved["cards"]) == len(before["cards"]) + 2
    assert saved == response.json()["board"]


def test_chat_applies_multiple_card_operations_in_order(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sign_in(client)
    install_model_response(
        monkeypatch,
        calls(
            {
                "operation": "create",
                "columnId": "col-backlog",
                "title": "AI-created card",
                "details": "Created by chat",
            },
            {
                "operation": "edit",
                "cardId": "card-2",
                "title": "Updated customer signals",
                "details": "Updated notes",
            },
            {
                "operation": "move",
                "cardId": "card-1",
                "columnId": "col-done",
                "position": 1,
            },
        ),
    )

    response = client.post("/api/ai/chat", json={"message": "Make these updates."})

    assert response.status_code == 200
    result = response.json()
    board = result["board"]
    created_id = board["columns"][0]["cardIds"][-1]
    assert result["answer"] == "Applied 3 card changes."
    assert board["cards"][created_id] == {
        "id": created_id,
        "title": "AI-created card",
        "details": "Created by chat",
    }
    assert board["cards"]["card-2"]["title"] == "Updated customer signals"
    assert board["cards"]["card-2"]["details"] == "Updated notes"
    assert board["columns"][0]["cardIds"] == ["card-2", created_id]
    assert board["columns"][4]["cardIds"] == ["card-7", "card-1", "card-8"]


@pytest.mark.parametrize(
    "content",
    [
        AssistantMessage.model_validate({"tool_calls": [
            {"type": "function", "function": {"name": "edit_card", "arguments": "{not json"}}
        ]}),
        calls({"operation": "delete", "cardId": "card-1"}),
        calls({"operation": "move", "cardId": "card-1", "columnId": "col-done",
               "position": 0, "userId": "user-2"}),
    ],
)
def test_chat_rejects_malformed_or_unsupported_output_without_mutation(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    content: AssistantMessage,
) -> None:
    sign_in(client)
    before = client.get("/api/board").json()
    install_model_response(monkeypatch, content)

    response = client.post("/api/ai/chat", json={"message": "Change something."})

    assert response.status_code == 502
    assert client.get("/api/board").json() == before


@pytest.mark.parametrize(
    "invalid_change",
    [
        {
            "operation": "edit",
            "cardId": "not-a-card",
            "title": "Invalid reference",
            "details": "",
        },
        {
            "operation": "create",
            "columnId": "not-a-column",
            "title": "Invalid destination",
            "details": "",
        },
    ],
)
def test_chat_rejects_partially_invalid_changes_without_mutation(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    invalid_change: dict[str, str],
) -> None:
    sign_in(client)
    before = client.get("/api/board").json()
    install_model_response(
        monkeypatch,
        calls(
            {
                "operation": "edit",
                "cardId": "card-2",
                "title": "Valid first operation",
                "details": "Should not persist",
            },
            invalid_change,
        ),
    )

    response = client.post("/api/ai/chat", json={"message": "Update cards."})

    assert response.status_code == 502
    assert client.get("/api/board").json() == before


def test_chat_does_not_call_provider_for_unauthorized_requests(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_if_called(*_: object, **__: object) -> None:
        pytest.fail("OpenRouter must not be called for an unauthorized request")

    monkeypatch.setattr(main_module, "complete_chat", fail_if_called)

    response = client.post("/api/ai/chat", json={"message": "Hello"})

    assert response.status_code == 401


def test_chat_provider_failure_does_not_mutate_board(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sign_in(client)
    before = client.get("/api/board").json()

    async def fail(
        *_: object,
        **__: object,
    ) -> str:
        raise OpenRouterProviderError("OpenRouter transport failed (ConnectError)")

    monkeypatch.setattr(main_module, "complete_chat", fail)
    response = client.post("/api/ai/chat", json={"message": "Move a card."})

    assert response.status_code == 502
    assert client.get("/api/board").json() == before


def test_chat_rejects_invalid_positions_without_mutation(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sign_in(client)
    before = client.get("/api/board").json()
    install_model_response(
        monkeypatch,
        calls(
            {
                "operation": "move",
                "cardId": "card-1",
                "columnId": "col-done",
                "position": 20,
            }
        ),
    )

    response = client.post("/api/ai/chat", json={"message": "Move card 1."})

    assert response.status_code == 502
    assert client.get("/api/board").json() == before
