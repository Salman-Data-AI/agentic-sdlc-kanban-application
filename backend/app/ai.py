import json
import sqlite3
import uuid
from typing import Annotated, Literal, TypeAlias

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.database import BoardData, CardData, read_board, write_card_orders
from app.openrouter import OpenRouterMessage

NonEmptyText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
]


class AIModel(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class ChatHistoryMessage(AIModel):
    role: Literal["user", "assistant"]
    content: Annotated[str, StringConstraints(min_length=1, max_length=4000)]


class AIChatRequest(AIModel):
    message: NonEmptyText
    history: list[ChatHistoryMessage] = Field(default_factory=list, max_length=20)


class CreateCardChange(AIModel):
    operation: Literal["create"]
    column_id: str = Field(alias="columnId")
    title: NonEmptyText
    details: str


class EditCardChange(AIModel):
    operation: Literal["edit"]
    card_id: str = Field(alias="cardId")
    title: NonEmptyText
    details: str


class MoveCardChange(AIModel):
    operation: Literal["move"]
    card_id: str = Field(alias="cardId")
    column_id: str = Field(alias="columnId")
    position: int = Field(ge=0, strict=True)


CardChange: TypeAlias = CreateCardChange | EditCardChange | MoveCardChange


class AIChatResponse(AIModel):
    answer: NonEmptyText
    changes: list[CardChange] = Field(max_length=20)


class AIResponseError(Exception):
    pass


def response_format() -> dict[str, object]:
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "kanban_board_response",
            "strict": True,
            "schema": AIChatResponse.model_json_schema(by_alias=True),
        },
    }


def build_chat_messages(
    board: BoardData,
    request: AIChatRequest,
) -> list[OpenRouterMessage]:
    system_message = (
        "Answer the user's project-management question and propose only card "
        "create, edit, or move operations. Return an empty changes array when "
        "no board change is needed. Use only card and column IDs in the board; "
        "do not invent IDs. A create operation appends a new card to its "
        "column. A move position is a zero-based destination index after the "
        "card is removed from its current position. The server applies all "
        "operations in order or none of them. Return one JSON object with "
        "exactly two required fields: answer and changes. Always include a "
        "non-empty, user-facing answer, even when there are no board changes. "
        "Use an empty changes array when no update is needed. For example: "
        '{\"answer\":\"I can help with your board.\",\"changes\":[]}.\n'
        "Each change must use one of these exact shapes. Do not use a type "
        "field, a nested card object, fromColumnId, toColumnId, or toIndex:\n"
        "Create: "
        '{\"operation\":\"create\",\"columnId\":\"col-backlog\",'
        '\"title\":\"Example title\",\"details\":\"Example details\"}\n'
        "Edit: "
        '{\"operation\":\"edit\",\"cardId\":\"card-1\",'
        '\"title\":\"Example title\",\"details\":\"Example details\"}\n'
        "Move: "
        '{\"operation\":\"move\",\"cardId\":\"card-1\",'
        '\"columnId\":\"col-done\",\"position\":0}\n'
        "Use only operation values create, edit, and move, and use only IDs "
        "that appear in the board.\n"
        "Current user's board JSON:\n"
        f"{json.dumps(board, ensure_ascii=False, separators=(',', ':'))}"
    )
    messages: list[OpenRouterMessage] = [
        {"role": "system", "content": system_message}
    ]
    messages.extend(
        {"role": item.role, "content": item.content}
        for item in request.history
    )
    messages.append({"role": "user", "content": request.message})
    return messages


def apply_board_changes(
    connection: sqlite3.Connection,
    board_id: str,
    board: BoardData,
    changes: list[CardChange],
) -> BoardData:
    orders = {
        column["id"]: list(column["cardIds"])
        for column in board["columns"]
    }
    cards: dict[str, CardData] = {
        card_id: dict(card) for card_id, card in board["cards"].items()
    }
    new_cards: list[CardData] = []
    new_card_columns: dict[str, str] = {}
    edited_card_ids: set[str] = set()
    positions_changed = False

    for change in changes:
        if isinstance(change, CreateCardChange):
            if change.column_id not in orders:
                raise AIResponseError("AI response references an unknown column")
            card_id = str(uuid.uuid4())
            card: CardData = {
                "id": card_id,
                "title": change.title,
                "details": change.details,
            }
            cards[card_id] = card
            new_cards.append(card)
            new_card_columns[card_id] = change.column_id
            orders[change.column_id].append(card_id)
            positions_changed = True
        elif isinstance(change, EditCardChange):
            if change.card_id not in cards:
                raise AIResponseError("AI response references an unknown card")
            cards[change.card_id] = {
                "id": change.card_id,
                "title": change.title,
                "details": change.details,
            }
            edited_card_ids.add(change.card_id)
        else:
            if change.card_id not in cards:
                raise AIResponseError("AI response references an unknown card")
            if change.column_id not in orders:
                raise AIResponseError("AI response references an unknown column")
            source_column = next(
                (
                    column_id
                    for column_id, card_ids in orders.items()
                    if change.card_id in card_ids
                ),
                None,
            )
            if source_column is None:
                raise AIResponseError("AI response references an unknown card")
            orders[source_column].remove(change.card_id)
            destination = orders[change.column_id]
            if change.position > len(destination):
                raise AIResponseError("AI response contains an invalid card position")
            destination.insert(change.position, change.card_id)
            positions_changed = True

    for card_id in edited_card_ids:
        card = cards[card_id]
        connection.execute(
            """
            UPDATE cards SET title = ?, details = ?
            WHERE board_id = ? AND id = ?
            """,
            (card["title"], card["details"], board_id, card_id),
        )

    for card in new_cards:
        column_id = new_card_columns[card["id"]]
        position = connection.execute(
            """
            SELECT COALESCE(MAX(position), -1) + 1
            FROM cards
            WHERE board_id = ? AND column_id = ?
            """,
            (board_id, column_id),
        ).fetchone()[0]
        connection.execute(
            """
            INSERT INTO cards
                (board_id, id, column_id, title, details, position)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                board_id,
                card["id"],
                column_id,
                card["title"],
                card["details"],
                position,
            ),
        )

    if positions_changed:
        write_card_orders(connection, board_id, orders)
    return read_board(connection, board_id)
