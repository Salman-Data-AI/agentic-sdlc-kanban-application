# SQLite database proposal

The approved schema is recorded in
[kanban-schema.json](./kanban-schema.json).

## Tables and relationships

- `users` stores user identities. `username` is unique. The MVP inserts the
  demo identity `id = "user", username = "user"`; the literal MVP password
  remains a server-side constant and is not stored in SQLite.
- `boards` belongs to one user. A unique constraint on `user_id` enforces at
  most one board per user while allowing multiple users.
- `board_columns` belongs to a board and stores its editable title and zero-based
  display position. Its composite key `(board_id, id)` allows every board to
  use the existing fixed column IDs, such as `col-backlog`.
- `cards` belongs to a board and references one of that board's `board_columns`.
  `title` and `details` hold the card content; `position` records order within
  its column. The composite foreign key prevents a card from referring to a
  column on another user's board.

Column count and identity are application rules: each new board gets the
existing five columns, which may be renamed but not added or removed in the
MVP. The initial column and card data is defined in `backend/app/seed.py`,
matching the original frontend demo, and inserted only when that user's board
is first created.

## SQLite and initialization

- Use Python's built-in `sqlite3` module; no ORM is proposed for this MVP.
- Create the database file and tables automatically when the service starts.
  Enable `PRAGMA foreign_keys = ON` for every connection.
- Record the schema version in `PRAGMA user_version`; refuse to start against a
  database created by a newer schema version.
- Use `KANBAN_DATA_DIR` as the data directory and store the database at
  `kanban.sqlite3` inside it. Docker Compose already mounts the persistent
  named volume `kanban-data` at `/data` and sets `KANBAN_DATA_DIR=/data`.
- Outside Docker, default to `backend/data/kanban.sqlite3`.
- In tests, point `KANBAN_DATA_DIR` at a temporary directory so test data does
  not affect a user's board.
- Create the board, its five columns, and initial cards in one transaction on
  first board access; do not reseed or overwrite an existing board.

## Ordering and updates

Column and card positions are zero-based integers. The unique constraints
prevent duplicate positions within a board or column. Column renames update
only `board_columns.title`. Card edits update `cards.title` and
`cards.details`; deletion removes the card; moves update `column_id`; reorders
update `position`.

Apply each mutation in a transaction and keep positions contiguous. When a
reorder or move could temporarily collide with the unique position constraint,
the implementation should use temporary positions within that same
transaction before writing the final order.

The schema deliberately does not store the MVP password or chat history.
Supporting additional authentication methods later may require a separate
schema change.

## Session and API behavior

FastAPI owns login, logout, and session checks. The signed session cookie is
`HttpOnly` and `SameSite=Strict`; board operations derive the user from this
server-side session rather than accepting a user ID from the browser. The
session endpoints are `POST /api/auth/login`, `POST /api/auth/logout`, and
`GET /api/auth/me`. Authenticated board operations are:

| Method | Path | Operation |
| --- | --- | --- |
| `GET` | `/api/board` | Read the signed-in user's board |
| `PATCH` | `/api/board/columns/{columnId}` | Rename a column |
| `POST` | `/api/board/columns/{columnId}/cards` | Create a card |
| `PUT` | `/api/board/cards/{cardId}` | Edit a card |
| `PATCH` | `/api/board/cards/{cardId}/position` | Move or reorder a card |
| `DELETE` | `/api/board/cards/{cardId}` | Delete a card |

Each successful mutation returns the resulting board snapshot; the frontend
replaces its displayed board with that server-confirmed state.

`SESSION_SECRET` can be set in the root `.env` file and is passed to the
container by Docker Compose. If it is unset, the app generates a process-local
secret and users must sign in again after a restart; the SQLite board data is
unaffected.
