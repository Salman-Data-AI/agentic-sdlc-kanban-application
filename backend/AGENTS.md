# Backend guide

## Current implementation

The backend is a FastAPI application managed with `uv`.

- `app/main.py` defines health, session, and board routes and serves the
  statically exported frontend at `/`.
- `app/database.py` initializes the SQLite schema, creates a user's initial
  board, and reads/writes board data.
- `app/seed.py` contains the initial five columns and eight demo cards.
- `app/static/` contains the sample HTML and its CSS and JavaScript assets.
- `tests/` contains pytest API and static-serving tests.
- `pyproject.toml` declares runtime and development dependencies; `uv.lock`
  pins the resolved dependency versions.

Login uses the MVP credentials `user` / `password` and issues a signed,
HTTP-only session cookie. The SQLite data directory is `/data` in Docker and
`backend/data/` by default outside Docker. Chat uses the free OpenRouter model and native tools described in `docs/AI-RESPONSE.md`.

## Commands

Run these from `backend/`:

- `uv sync --locked` installs runtime and development dependencies.
- `uv run pytest` runs the backend tests.
- `uv run uvicorn app.main:app --reload` starts the development server.

## Change guidance

- Keep API routes under `/api/` so they do not conflict with the frontend served
  at `/`.
- Scope every board query and mutation to the authenticated user from the
  server-side session; never accept a client-supplied user ID for authorization.
- Use `database_connection` for SQLite access so foreign keys are enabled and
  transactions commit or roll back with the request.
- Add focused pytest coverage for backend behavior and use temporary data for
  database tests.
- Read credentials and other secrets from the server environment; never embed
  them in static assets, responses, or logs.