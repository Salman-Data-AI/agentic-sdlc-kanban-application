import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.database import database_connection
from app.main import create_app
from app.openrouter import OpenRouterMessage, OpenRouterProviderError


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
    content: str,
    captured: dict[str, Any] | None = None,
) -> None:
    async def complete(
        messages: list[OpenRouterMessage],
        *,
        response_format: dict[str, object],
        max_tokens: int,
    ) -> str:
        if captured is not None:
            captured["messages"] = messages
            captured["response_format"] = response_format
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
        json.dumps({"answer": "Two cards are in Backlog.", "changes": []}),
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
    assert "Always include a non-empty, user-facing answer" in messages[0]["content"]
    assert (
        '{"answer":"I can help with your board.","changes":[]}'
        in messages[0]["content"]
    )
    assert "Do not use a type field, a nested card object" in messages[0]["content"]
    assert (
        '{"operation":"create","columnId":"col-backlog",'
        '"title":"Example title","details":"Example details"}'
        in messages[0]["content"]
    )
    assert (
        '{"operation":"edit","cardId":"card-1",'
        '"title":"Example title","details":"Example details"}'
        in messages[0]["content"]
    )
    assert (
        '{"operation":"move","cardId":"card-1",'
        '"columnId":"col-done","position":0}'
        in messages[0]["content"]
    )
    assert messages[1:] == [
        {"role": "user", "content": "I am reviewing the board."},
        {"role": "assistant", "content": "What would you like to know?"},
        {"role": "user", "content": "How many cards are in Backlog?"},
    ]
    assert captured["response_format"]["type"] == "json_schema"
    assert captured["max_tokens"] == 2048


def test_chat_retries_an_incomplete_structured_response(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sign_in(client)
    before = client.get("/api/board").json()
    malformed = '{"answer":"Current status is on track.","changes":'
    responses = iter(
        [
            malformed,
            json.dumps(
                {
                    "answer": "Current status is on track.",
                    "changes": [],
                }
            ),
        ]
    )
    calls: list[list[OpenRouterMessage]] = []

    async def complete(
        messages: list[OpenRouterMessage],
        *,
        response_format: dict[str, object],
        max_tokens: int,
    ) -> str:
        calls.append(list(messages))
        return next(responses)

    monkeypatch.setattr(main_module, "complete_chat", complete)
    response = client.post(
        "/api/ai/chat",
        json={
            "message": (
                "what's the current status of the project. "
                "Be concise in your answer."
            )
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "answer": "Current status is on track.",
        "board": before,
    }
    assert len(calls) == 2
    assert calls[1][-2] == {"role": "assistant", "content": malformed}
    assert calls[1][-1]["role"] == "user"
    assert "Start over and return one complete JSON object" in calls[1][-1][
        "content"
    ]


def test_chat_applies_multiple_card_operations_in_order(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sign_in(client)
    install_model_response(
        monkeypatch,
        json.dumps(
            {
                "answer": "I added, updated, and moved cards.",
                "changes": [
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
                ],
            }
        ),
    )

    response = client.post("/api/ai/chat", json={"message": "Make these updates."})

    assert response.status_code == 200
    result = response.json()
    board = result["board"]
    created_id = board["columns"][0]["cardIds"][-1]
    assert result["answer"] == "I added, updated, and moved cards."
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
        "{not json",
        json.dumps(
            {
                "answer": "Done.",
                "changes": [
                    {
                        "operation": "delete",
                        "cardId": "card-1",
                    }
                ],
            }
        ),
        json.dumps({"answer": "Done.", "changes": [], "userId": "user-2"}),
    ],
)
def test_chat_rejects_malformed_or_unsupported_output_without_mutation(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    content: str,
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
        json.dumps(
            {
                "answer": "I will make the requested changes.",
                "changes": [
                    {
                        "operation": "edit",
                        "cardId": "card-2",
                        "title": "Valid first operation",
                        "details": "Should not persist",
                    },
                    invalid_change,
                ],
            }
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
        json.dumps(
            {
                "answer": "Move the card.",
                "changes": [
                    {
                        "operation": "move",
                        "cardId": "card-1",
                        "columnId": "col-done",
                        "position": 20,
                    }
                ],
            }
        ),
    )

    response = client.post("/api/ai/chat", json={"message": "Move card 1."})

    assert response.status_code == 502
    assert client.get("/api/board").json() == before
