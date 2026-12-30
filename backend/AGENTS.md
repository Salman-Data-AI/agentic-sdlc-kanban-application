# Backend guide

## Current implementation

The backend is a FastAPI application managed with `uv`.

- `app/main.py` defines the health and example API routes and serves the
  temporary sample page at `/`.
- `app/static/` contains the sample HTML and its CSS and JavaScript assets.
- `tests/` contains pytest API and static-serving tests.
- `pyproject.toml` declares runtime and development dependencies; `uv.lock`
  pins the resolved dependency versions.

The current scaffold has no authentication, database, or AI integration yet.
The SQLite data directory is reserved at runtime as `/data` in Docker.

## Commands

Run these from `backend/`:

- `uv sync --locked` installs runtime and development dependencies.
- `uv run pytest` runs the backend tests.
- `uv run uvicorn app.main:app --reload` starts the development server.

## Change guidance

- Keep API routes under `/api/` so they do not conflict with the frontend served
  at `/`.
- Add focused pytest coverage for backend behavior and use temporary data for
  database tests.
- Read credentials and other secrets from the server environment; never embed
  them in static assets, responses, or logs.