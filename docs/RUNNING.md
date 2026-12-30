# Run locally

## Prerequisites

- Docker Desktop (Windows or macOS) or Docker Engine with the Compose plugin
  (Linux), with the daemon running.
- The root `.env` file is optional for this scaffold. Compose passes
  `OPENROUTER_API_KEY` through to the container when it is set; OpenRouter AI
  features require it.

## Start and stop

Run the commands from the repository root:

- macOS or Linux: `sh scripts/start.sh` to start; `sh scripts/stop.sh` to
  stop.
- Windows PowerShell: `.\scripts\start.ps1` to start;
  `.\scripts\stop.ps1` to stop. If script execution is restricted, run them
  with `powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1` and
  `powershell -ExecutionPolicy Bypass -File .\scripts\stop.ps1`.

The start script builds the image and starts the container in the background.
The stop script stops and removes the container. The named `kanban-data` volume
is retained.

## Check the scaffold

- Open `http://localhost:8000/` to see Kanban Studio.
- `http://localhost:8000/api/health` returns the service health response.
- Sign in with `user` / `password`. FastAPI owns the signed session cookie and
  exposes `/api/auth/login`, `/api/auth/logout`, and `/api/auth/me`.
- The authenticated `/api/board` API reads and updates the signed-in user's
  one board. The browser sends same-origin requests; user identity comes from
  the server session, not from browser-supplied user IDs.
- To verify OpenRouter connectivity, sign in and send `POST
  /api/ai/connectivity`. The operation returns the model's answer to `2 + 2`;
  `OPENROUTER_API_KEY` is used only by the backend.
- Signed-in `POST /api/ai/chat` requests answer questions about the current
  user's board and can apply validated card create, edit, and move operations.
  The board includes a responsive AI chat panel. See
  [AI-RESPONSE.md](./AI-RESPONSE.md) for the API request and response contract.
- The current OpenRouter model can intermittently return incomplete
  structured output. The backend retries once, then reports an error without
  changing the board if the response is still invalid. See
  [problem.md](./problem.md) for the known issue and evidence.
- Column renames, card creation, editing, deletion, and drag-and-drop ordering
  are saved to SQLite and loaded again after a reload or signing out and back
  in.
- SQLite data is stored in the retained Docker volume at
  `/data/kanban.sqlite3`.
- If `SESSION_SECRET` is unset, a container restart invalidates the session
  cookie, so sign in again; the board data remains in the retained volume.

The Docker image statically builds the Next.js frontend and serves it from
FastAPI at `/`. Most Playwright tests use a mocked API. To run the persistence
integration test against the running container, start it with the Windows
script above, then run this from `frontend/`:

```powershell
$env:PLAYWRIGHT_BASE_URL = "http://127.0.0.1:8000"
npm run test:e2e -- tests/persistence.live.spec.ts
Remove-Item Env:PLAYWRIGHT_BASE_URL
```
