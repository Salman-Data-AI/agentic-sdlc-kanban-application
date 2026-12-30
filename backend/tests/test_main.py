import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.database import database_connection
from app.main import create_app, get_current_user


@pytest.fixture
def database_path(tmp_path: Path) -> Path:
    return tmp_path / "kanban.sqlite3"


@pytest.fixture
def app(database_path: Path) -> FastAPI:
    return create_app(frontend_dir=None, database_path=database_path)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def signed_in_client(client: TestClient) -> TestClient:
    response = client.post(
        "/api/auth/login",
        json={"username": "user", "password": "password"},
    )
    assert response.status_code == 200
    return client


def test_database_initializes_on_startup(
    app: FastAPI,
    database_path: Path,
) -> None:
    with TestClient(app) as startup_client:
        assert startup_client.get("/api/health").status_code == 200

    assert database_path.is_file()
    with database_connection(database_path) as connection:
        user = connection.execute(
            "SELECT id, username FROM users WHERE id = 'user'"
        ).fetchone()
        board_count = connection.execute("SELECT COUNT(*) FROM boards").fetchone()[0]
        foreign_keys = connection.execute("PRAGMA foreign_keys").fetchone()[0]
        version = connection.execute("PRAGMA user_version").fetchone()[0]

    assert dict(user) == {"id": "user", "username": "user"}
    assert board_count == 0
    assert foreign_keys == 1
    assert version == 1


def test_database_rejects_a_newer_schema_version(database_path: Path) -> None:
    with database_connection(database_path) as connection:
        connection.execute("PRAGMA user_version = 2")

    app = create_app(frontend_dir=None, database_path=database_path)
    with pytest.raises(RuntimeError, match="newer than supported"):
        with TestClient(app):
            pass


def test_health_and_example_endpoints(client: TestClient) -> None:
    health = client.get("/api/health")
    hello = client.get("/api/hello")

    assert health.status_code == 200
    assert health.json() == {"status": "ok"}
    assert hello.status_code == 200
    assert hello.json() == {"message": "Hello from FastAPI"}


def test_root_serves_sample_page(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert "Kanban API Scaffold" in response.text
    assert "/assets/app.js" in response.text


def test_static_asset_is_served(client: TestClient) -> None:
    response = client.get("/assets/app.js")

    assert response.status_code == 200
    assert 'fetch("/api/hello")' in response.text


def test_exported_frontend_is_served(tmp_path: Path, database_path: Path) -> None:
    (tmp_path / "_next" / "static").mkdir(parents=True)
    (tmp_path / "index.html").write_text("<h1>Kanban Studio</h1>", encoding="utf-8")
    (tmp_path / "_next" / "static" / "app.js").write_text(
        "export const ready = true;",
        encoding="utf-8",
    )
    app = create_app(frontend_dir=tmp_path, database_path=database_path)

    with TestClient(app) as static_client:
        root = static_client.get("/")
        asset = static_client.get("/_next/static/app.js")

    assert root.status_code == 200
    assert "Kanban Studio" in root.text
    assert asset.status_code == 200
    assert asset.text == "export const ready = true;"


def test_login_logout_and_protected_routes(client: TestClient) -> None:
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/board").status_code == 401

    invalid_login = client.post(
        "/api/auth/login",
        json={"username": "user", "password": "wrong"},
    )
    assert invalid_login.status_code == 401
    assert client.get("/api/auth/me").status_code == 401

    login = client.post(
        "/api/auth/login",
        json={"username": "user", "password": "password"},
    )
    assert login.status_code == 200
    assert login.json() == {"userId": "user", "username": "user"}
    assert "httponly" in login.headers["set-cookie"].lower()
    assert "samesite=strict" in login.headers["set-cookie"].lower()
    assert client.get("/api/auth/me").json() == {
        "userId": "user",
        "username": "user",
    }

    logout = client.post("/api/auth/logout")
    assert logout.status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/board").status_code == 401


def test_board_is_seeded_once_and_persists_after_restart(
    signed_in_client: TestClient,
    database_path: Path,
) -> None:
    first_read = signed_in_client.get("/api/board")
    board = first_read.json()

    assert first_read.status_code == 200
    assert [column["title"] for column in board["columns"]] == [
        "Backlog",
        "Discovery",
        "In Progress",
        "Review",
        "Done",
    ]
    assert len(board["cards"]) == 8
    assert board["columns"][0]["cardIds"] == ["card-1", "card-2"]
    assert signed_in_client.get("/api/board").json() == board

    with database_connection(database_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM boards").fetchone()[0] == 1

    restarted_app = create_app(frontend_dir=None, database_path=database_path)
    with TestClient(restarted_app) as restarted_client:
        restarted_client.post(
            "/api/auth/login",
            json={"username": "user", "password": "password"},
        )
        assert restarted_client.get("/api/board").json() == board


def test_board_mutations(
    signed_in_client: TestClient,
    database_path: Path,
) -> None:
    renamed = signed_in_client.patch(
        "/api/board/columns/col-backlog",
        json={"title": "  Triage  "},
    )
    assert renamed.status_code == 200
    assert renamed.json()["columns"][0]["title"] == "Triage"

    created = signed_in_client.post(
        "/api/board/columns/col-backlog/cards",
        json={"title": " New card ", "details": "Initial notes"},
    )
    assert created.status_code == 200
    board = created.json()
    new_card_id = board["columns"][0]["cardIds"][-1]
    assert board["cards"][new_card_id] == {
        "id": new_card_id,
        "title": "New card",
        "details": "Initial notes",
    }

    updated = signed_in_client.put(
        f"/api/board/cards/{new_card_id}",
        json={"title": "Updated card", "details": "Revised notes"},
    )
    assert updated.status_code == 200
    assert updated.json()["cards"][new_card_id]["title"] == "Updated card"
    assert updated.json()["cards"][new_card_id]["details"] == "Revised notes"

    moved = signed_in_client.patch(
        f"/api/board/cards/{new_card_id}/position",
        json={"columnId": "col-done", "position": 1},
    )
    assert moved.status_code == 200
    assert moved.json()["columns"][4]["cardIds"] == [
        "card-7",
        new_card_id,
        "card-8",
    ]

    reordered = signed_in_client.patch(
        f"/api/board/cards/{new_card_id}/position",
        json={"columnId": "col-done", "position": 0},
    )
    assert reordered.json()["columns"][4]["cardIds"] == [
        new_card_id,
        "card-7",
        "card-8",
    ]

    deleted = signed_in_client.delete(f"/api/board/cards/{new_card_id}")
    assert deleted.status_code == 200
    assert new_card_id not in deleted.json()["cards"]
    assert deleted.json()["columns"][4]["cardIds"] == ["card-7", "card-8"]

    with database_connection(database_path) as connection:
        positions = connection.execute(
            """
            SELECT column_id, position
            FROM cards
            WHERE board_id = (SELECT id FROM boards WHERE user_id = 'user')
            ORDER BY column_id, position
            """
        ).fetchall()
    positions_by_column: dict[str, list[int]] = {}
    for row in positions:
        positions_by_column.setdefault(row["column_id"], []).append(row["position"])
    assert all(
        column_positions == list(range(len(column_positions)))
        for column_positions in positions_by_column.values()
    )


def test_invalid_board_changes_return_client_errors(
    signed_in_client: TestClient,
) -> None:
    assert (
        signed_in_client.patch(
            "/api/board/columns/not-a-column",
            json={"title": "Nope"},
        ).status_code
        == 404
    )
    assert (
        signed_in_client.post(
            "/api/board/columns/not-a-column/cards",
            json={"title": "Nope"},
        ).status_code
        == 404
    )
    assert (
        signed_in_client.post(
            "/api/board/columns/col-backlog/cards",
            json={"title": "   "},
        ).status_code
        == 422
    )
    assert (
        signed_in_client.put(
            "/api/board/cards/missing",
            json={"title": "Nope"},
        ).status_code
        == 404
    )
    assert (
        signed_in_client.patch(
            "/api/board/cards/card-1/position",
            json={"columnId": "missing", "position": 0},
        ).status_code
        == 404
    )
    assert (
        signed_in_client.patch(
            "/api/board/cards/card-1/position",
            json={"columnId": "col-backlog", "position": 10},
        ).status_code
        == 422
    )
    assert signed_in_client.delete("/api/board/cards/missing").status_code == 404


def test_board_api_is_scoped_to_the_authenticated_user(
    app: FastAPI,
    client: TestClient,
    signed_in_client: TestClient,
    database_path: Path,
) -> None:
    first_board = signed_in_client.get("/api/board").json()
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
            ("board-2", "col-backlog", "Second user's board", 0),
        )

    app.dependency_overrides[get_current_user] = lambda: {
        "id": "user-2",
        "username": "second",
    }
    try:
        second_board = client.get("/api/board").json()
        assert second_board["columns"][0]["title"] == "Second user's board"
        assert second_board["cards"] == {}
        assert (
            client.put(
                "/api/board/cards/card-1",
                json={"title": "Attempted access", "details": ""},
            ).status_code
            == 404
        )
    finally:
        app.dependency_overrides.clear()

    assert signed_in_client.get("/api/board").json() == first_board


def test_database_constraints_keep_boards_and_cards_within_their_owner(
    signed_in_client: TestClient,
    database_path: Path,
) -> None:
    signed_in_client.get("/api/board")
    with database_connection(database_path) as connection:
        first_board_id = connection.execute(
            "SELECT id FROM boards WHERE user_id = 'user'"
        ).fetchone()["id"]
        connection.execute(
            "INSERT INTO users (id, username) VALUES (?, ?)",
            ("user-2", "second"),
        )
        connection.execute(
            "INSERT INTO boards (id, user_id) VALUES (?, ?)",
            ("board-2", "user-2"),
        )

        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO boards (id, user_id) VALUES (?, ?)",
                ("duplicate-board", "user"),
            )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """
                INSERT INTO cards
                    (board_id, id, column_id, title, details, position)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                ("board-2", "cross-board-card", "col-backlog", "Invalid", "", 0),
            )

    assert first_board_id
