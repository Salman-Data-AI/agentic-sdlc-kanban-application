import hmac
import os
import secrets
import sqlite3
import uuid
from collections.abc import AsyncGenerator, Generator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, TypedDict

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from starlette.middleware.sessions import SessionMiddleware

from app.ai import (
    AIChatRequest,
    AIChatResponse,
    AIResponseError,
    apply_board_changes,
    build_chat_messages,
    response_format,
)
from app.database import (
    BoardData,
    database_connection,
    default_database_path,
    ensure_board,
    initialize_database,
    read_board,
    read_card_orders,
    write_card_orders,
)
from app.openrouter import (
    OpenRouterConfigurationError,
    OpenRouterMessage,
    OpenRouterProviderError,
    OpenRouterTimeoutError,
    complete_chat,
    complete_text,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend" / "out"
DEMO_USERNAME = "user"
DEMO_PASSWORD = "password"

NonEmptyTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class LoginRequest(BaseModel):
    username: str
    password: str


class ColumnRenameRequest(BaseModel):
    title: NonEmptyTitle


class CardCreateRequest(BaseModel):
    title: NonEmptyTitle
    details: str = ""


class CardUpdateRequest(BaseModel):
    title: NonEmptyTitle
    details: str = ""


class CardMoveRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    column_id: str = Field(alias="columnId")
    position: int = Field(ge=0)


class CurrentUser(TypedDict):
    id: str
    username: str


def get_database(request: Request) -> Generator[sqlite3.Connection, None, None]:
    database_path = Path(request.app.state.database_path)
    with database_connection(database_path) as connection:
        yield connection


def get_current_user(
    request: Request,
    connection: Annotated[sqlite3.Connection, Depends(get_database)],
) -> CurrentUser:
    user_id = request.session.get("user_id")
    if not isinstance(user_id, str):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    row = connection.execute(
        "SELECT id, username FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if row is None:
        request.session.clear()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    return {"id": row["id"], "username": row["username"]}


async def complete_ai_response(
    messages: list[OpenRouterMessage],
) -> AIChatResponse:
    structured_response_format = response_format()
    try:
        content = await complete_chat(
            messages,
            response_format=structured_response_format,
            max_tokens=2048,
        )
        return AIChatResponse.model_validate_json(content)
    except ValidationError:
        messages.extend(
            [
                {
                    "role": "assistant",
                    "content": content,
                },
                {
                    "role": "user",
                    "content": (
                        "Your previous response was incomplete or invalid. "
                        "Start over and return one complete JSON object "
                        "matching the system instructions. Include both "
                        "answer and changes, with changes set to [] when no "
                        "board update is needed. Do not leave the object "
                        "unfinished."
                    ),
                },
            ]
        )

    try:
        content = await complete_chat(
            messages,
            response_format=structured_response_format,
            max_tokens=2048,
        )
        return AIChatResponse.model_validate_json(content)
    except ValidationError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="OpenRouter returned an invalid structured response.",
        ) from error


def create_app(
    frontend_dir: Path | None = FRONTEND_DIR,
    database_path: Path | None = None,
) -> FastAPI:
    resolved_database_path = (
        database_path if database_path is not None else default_database_path()
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
        initialize_database(resolved_database_path)
        yield

    app = FastAPI(title="Kanban API", lifespan=lifespan)
    app.state.database_path = resolved_database_path
    app.add_middleware(
        SessionMiddleware,
        secret_key=os.environ.get("SESSION_SECRET") or secrets.token_urlsafe(32),
        session_cookie="kanban_session",
        same_site="strict",
    )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/hello")
    def hello() -> dict[str, str]:
        return {"message": "Hello from FastAPI"}

    @app.post("/api/auth/login")
    def login(
        credentials: LoginRequest,
        request: Request,
        connection: Annotated[sqlite3.Connection, Depends(get_database)],
    ) -> dict[str, str]:
        request.session.clear()
        valid_username = hmac.compare_digest(credentials.username, DEMO_USERNAME)
        valid_password = hmac.compare_digest(credentials.password, DEMO_PASSWORD)
        if not valid_username or not valid_password:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid username or password",
            )

        user = connection.execute(
            "SELECT id, username FROM users WHERE username = ?",
            (DEMO_USERNAME,),
        ).fetchone()
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="MVP user is missing from the database",
            )

        request.session["user_id"] = user["id"]
        return {"userId": user["id"], "username": user["username"]}

    @app.post("/api/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
    def logout(request: Request) -> Response:
        request.session.clear()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.get("/api/auth/me")
    def current_session(
        current_user: Annotated[CurrentUser, Depends(get_current_user)],
    ) -> dict[str, str]:
        return {
            "userId": current_user["id"],
            "username": current_user["username"],
        }

    @app.post("/api/ai/connectivity")
    async def ai_connectivity(
        current_user: Annotated[CurrentUser, Depends(get_current_user)],
    ) -> dict[str, str]:
        try:
            answer = await complete_text(
                "What is 2 + 2? Reply with only the number."
            )
        except OpenRouterConfigurationError as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="OpenRouter is not configured. Set OPENROUTER_API_KEY.",
            ) from error
        except OpenRouterTimeoutError as error:
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail="OpenRouter request timed out. Please try again.",
            ) from error
        except OpenRouterProviderError as error:
            detail = (
                f"OpenRouter returned HTTP {error.status_code}."
                if error.status_code is not None
                else str(error)
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=detail,
            ) from error
        return {"answer": answer.strip()}

    @app.post("/api/ai/chat")
    async def ai_chat(
        chat: AIChatRequest,
        connection: Annotated[sqlite3.Connection, Depends(get_database)],
        current_user: Annotated[CurrentUser, Depends(get_current_user)],
    ) -> dict[str, object]:
        board_id = ensure_board(connection, current_user["id"])
        board = read_board(connection, board_id)
        connection.commit()

        try:
            ai_response = await complete_ai_response(
                build_chat_messages(board, chat)
            )
        except OpenRouterConfigurationError as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="OpenRouter is not configured. Set OPENROUTER_API_KEY.",
            ) from error
        except OpenRouterTimeoutError as error:
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail="OpenRouter request timed out. Please try again.",
            ) from error
        except OpenRouterProviderError as error:
            detail = (
                f"OpenRouter returned HTTP {error.status_code}."
                if error.status_code is not None
                else str(error)
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=detail,
            ) from error

        connection.execute("BEGIN IMMEDIATE")
        current_board = read_board(connection, board_id)
        try:
            updated_board = apply_board_changes(
                connection,
                board_id,
                current_board,
                ai_response.changes,
            )
        except AIResponseError as error:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=str(error),
            ) from error
        return {"answer": ai_response.answer, "board": updated_board}

    @app.get("/api/board")
    def get_board(
        connection: Annotated[sqlite3.Connection, Depends(get_database)],
        current_user: Annotated[CurrentUser, Depends(get_current_user)],
    ) -> BoardData:
        board_id = ensure_board(connection, current_user["id"])
        return read_board(connection, board_id)

    @app.patch("/api/board/columns/{column_id}")
    def rename_column(
        column_id: str,
        update: ColumnRenameRequest,
        connection: Annotated[sqlite3.Connection, Depends(get_database)],
        current_user: Annotated[CurrentUser, Depends(get_current_user)],
    ) -> BoardData:
        board_id = ensure_board(connection, current_user["id"])
        result = connection.execute(
            """
            UPDATE board_columns
            SET title = ?
            WHERE board_id = ? AND id = ?
            """,
            (update.title, board_id, column_id),
        )
        if result.rowcount == 0:
            raise HTTPException(status_code=404, detail="Column not found")
        return read_board(connection, board_id)

    @app.post("/api/board/columns/{column_id}/cards")
    def create_card(
        column_id: str,
        card: CardCreateRequest,
        connection: Annotated[sqlite3.Connection, Depends(get_database)],
        current_user: Annotated[CurrentUser, Depends(get_current_user)],
    ) -> BoardData:
        board_id = ensure_board(connection, current_user["id"])
        column = connection.execute(
            """
            SELECT 1 FROM board_columns
            WHERE board_id = ? AND id = ?
            """,
            (board_id, column_id),
        ).fetchone()
        if column is None:
            raise HTTPException(status_code=404, detail="Column not found")

        position = connection.execute(
            """
            SELECT COUNT(*) FROM cards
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
            (board_id, str(uuid.uuid4()), column_id, card.title, card.details, position),
        )
        return read_board(connection, board_id)

    @app.put("/api/board/cards/{card_id}")
    def update_card(
        card_id: str,
        update: CardUpdateRequest,
        connection: Annotated[sqlite3.Connection, Depends(get_database)],
        current_user: Annotated[CurrentUser, Depends(get_current_user)],
    ) -> BoardData:
        board_id = ensure_board(connection, current_user["id"])
        result = connection.execute(
            """
            UPDATE cards
            SET title = ?, details = ?
            WHERE board_id = ? AND id = ?
            """,
            (update.title, update.details, board_id, card_id),
        )
        if result.rowcount == 0:
            raise HTTPException(status_code=404, detail="Card not found")
        return read_board(connection, board_id)

    @app.patch("/api/board/cards/{card_id}/position")
    def move_card(
        card_id: str,
        update: CardMoveRequest,
        connection: Annotated[sqlite3.Connection, Depends(get_database)],
        current_user: Annotated[CurrentUser, Depends(get_current_user)],
    ) -> BoardData:
        board_id = ensure_board(connection, current_user["id"])
        card = connection.execute(
            """
            SELECT column_id FROM cards
            WHERE board_id = ? AND id = ?
            """,
            (board_id, card_id),
        ).fetchone()
        if card is None:
            raise HTTPException(status_code=404, detail="Card not found")

        orders = read_card_orders(connection, board_id)
        source_column_id = card["column_id"]
        if update.column_id not in orders:
            raise HTTPException(status_code=404, detail="Column not found")
        if update.position > len(orders[update.column_id]):
            raise HTTPException(status_code=422, detail="Position is out of range")

        orders[source_column_id].remove(card_id)
        orders[update.column_id].insert(update.position, card_id)
        write_card_orders(connection, board_id, orders)
        return read_board(connection, board_id)

    @app.delete("/api/board/cards/{card_id}")
    def delete_card(
        card_id: str,
        connection: Annotated[sqlite3.Connection, Depends(get_database)],
        current_user: Annotated[CurrentUser, Depends(get_current_user)],
    ) -> BoardData:
        board_id = ensure_board(connection, current_user["id"])
        card = connection.execute(
            """
            SELECT column_id FROM cards
            WHERE board_id = ? AND id = ?
            """,
            (board_id, card_id),
        ).fetchone()
        if card is None:
            raise HTTPException(status_code=404, detail="Card not found")

        orders = read_card_orders(connection, board_id)
        orders[card["column_id"]].remove(card_id)
        connection.execute(
            "DELETE FROM cards WHERE board_id = ? AND id = ?",
            (board_id, card_id),
        )
        write_card_orders(connection, board_id, orders)
        return read_board(connection, board_id)

    if frontend_dir is not None and frontend_dir.is_dir():
        app.mount(
            "/",
            StaticFiles(directory=frontend_dir, html=True),
            name="frontend",
        )
    else:

        @app.get("/", include_in_schema=False)
        def index() -> FileResponse:
            return FileResponse(STATIC_DIR / "index.html")

        app.mount(
            "/assets",
            StaticFiles(directory=STATIC_DIR / "assets"),
            name="assets",
        )

    return app


app = create_app()
