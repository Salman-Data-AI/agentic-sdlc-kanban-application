import os
import sqlite3
import uuid
from collections.abc import Generator
from collections import defaultdict
from contextlib import closing, contextmanager
from pathlib import Path
from typing import TypedDict

from app.seed import INITIAL_CARDS, INITIAL_COLUMNS

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[1] / "data"
SCHEMA_VERSION = 1

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY NOT NULL,
    username TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS boards (
    id TEXT PRIMARY KEY NOT NULL,
    user_id TEXT NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS board_columns (
    board_id TEXT NOT NULL REFERENCES boards(id) ON DELETE CASCADE,
    id TEXT NOT NULL,
    title TEXT NOT NULL,
    position INTEGER NOT NULL CHECK (position >= 0),
    PRIMARY KEY (board_id, id),
    UNIQUE (board_id, position)
);

CREATE TABLE IF NOT EXISTS cards (
    board_id TEXT NOT NULL,
    id TEXT NOT NULL,
    column_id TEXT NOT NULL,
    title TEXT NOT NULL,
    details TEXT NOT NULL,
    position INTEGER NOT NULL CHECK (position >= 0),
    PRIMARY KEY (board_id, id),
    UNIQUE (board_id, column_id, position),
    FOREIGN KEY (board_id, column_id)
        REFERENCES board_columns(board_id, id) ON DELETE CASCADE
);
"""


class CardData(TypedDict):
    id: str
    title: str
    details: str


class ColumnData(TypedDict):
    id: str
    title: str
    cardIds: list[str]


class BoardData(TypedDict):
    columns: list[ColumnData]
    cards: dict[str, CardData]


def default_database_path() -> Path:
    data_dir = Path(os.environ.get("KANBAN_DATA_DIR") or DEFAULT_DATA_DIR)
    return data_dir / "kanban.sqlite3"


@contextmanager
def database_connection(
    database_path: Path,
) -> Generator[sqlite3.Connection, None, None]:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(
        sqlite3.connect(database_path, check_same_thread=False)
    ) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        with connection:
            yield connection


def initialize_database(database_path: Path) -> None:
    with database_connection(database_path) as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise RuntimeError(
                f"Database schema version {version} is newer than supported "
                f"version {SCHEMA_VERSION}"
            )
        connection.executescript(SCHEMA_SQL)
        connection.execute(
            "INSERT OR IGNORE INTO users (id, username) VALUES (?, ?)",
            ("user", "user"),
        )
        connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def ensure_board(connection: sqlite3.Connection, user_id: str) -> str:
    connection.execute("BEGIN IMMEDIATE")
    board = connection.execute(
        "SELECT id FROM boards WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    if board is not None:
        return str(board["id"])

    board_id = str(uuid.uuid4())
    connection.execute(
        "INSERT INTO boards (id, user_id) VALUES (?, ?)",
        (board_id, user_id),
    )
    connection.executemany(
        """
        INSERT INTO board_columns (board_id, id, title, position)
        VALUES (?, ?, ?, ?)
        """,
        (
            (board_id, column_id, title, position)
            for position, (column_id, title) in enumerate(INITIAL_COLUMNS)
        ),
    )

    positions: defaultdict[str, int] = defaultdict(int)
    for card_id, column_id, title, details in INITIAL_CARDS:
        connection.execute(
            """
            INSERT INTO cards
                (board_id, id, column_id, title, details, position)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                board_id,
                card_id,
                column_id,
                title,
                details,
                positions[column_id],
            ),
        )
        positions[column_id] += 1

    return board_id


def read_board(connection: sqlite3.Connection, board_id: str) -> BoardData:
    columns: list[ColumnData] = []
    card_ids_by_column: dict[str, list[str]] = {}
    for row in connection.execute(
        """
        SELECT id, title
        FROM board_columns
        WHERE board_id = ?
        ORDER BY position
        """,
        (board_id,),
    ):
        columns.append({"id": row["id"], "title": row["title"], "cardIds": []})
        card_ids_by_column[row["id"]] = columns[-1]["cardIds"]

    cards: dict[str, CardData] = {}
    for row in connection.execute(
        """
        SELECT id, column_id, title, details
        FROM cards
        WHERE board_id = ?
        ORDER BY column_id, position
        """,
        (board_id,),
    ):
        card_id = str(row["id"])
        cards[card_id] = {
            "id": card_id,
            "title": row["title"],
            "details": row["details"],
        }
        card_ids_by_column[row["column_id"]].append(card_id)

    return {"columns": columns, "cards": cards}


def read_card_orders(
    connection: sqlite3.Connection,
    board_id: str,
) -> dict[str, list[str]]:
    orders = {
        row["id"]: []
        for row in connection.execute(
            "SELECT id FROM board_columns WHERE board_id = ?",
            (board_id,),
        )
    }
    for row in connection.execute(
        """
        SELECT id, column_id
        FROM cards
        WHERE board_id = ?
        ORDER BY column_id, position
        """,
        (board_id,),
    ):
        orders[row["column_id"]].append(str(row["id"]))
    return orders


def write_card_orders(
    connection: sqlite3.Connection,
    board_id: str,
    orders: dict[str, list[str]],
) -> None:
    rows = connection.execute(
        "SELECT id, position FROM cards WHERE board_id = ? ORDER BY id",
        (board_id,),
    ).fetchall()
    offset = max((row["position"] for row in rows), default=-1) + len(rows) + 1
    for temporary_position, row in enumerate(rows):
        connection.execute(
            "UPDATE cards SET position = ? WHERE board_id = ? AND id = ?",
            (offset + temporary_position, board_id, row["id"]),
        )

    for column_id, card_ids in orders.items():
        for position, card_id in enumerate(card_ids):
            connection.execute(
                """
                UPDATE cards
                SET column_id = ?, position = ?
                WHERE board_id = ? AND id = ?
                """,
                (column_id, position, board_id, card_id),
            )
