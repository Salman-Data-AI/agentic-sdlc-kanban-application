# Run locally

## Prerequisites

- Docker Desktop (Windows or macOS) or Docker Engine with the Compose plugin
  (Linux), with the daemon running.
- The root `.env` file is optional for this scaffold. Compose passes
  `OPENROUTER_API_KEY` through to the container when it is set; AI features
  will use it in a later part.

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

- Open `http://localhost:8000/` to see the sample page.
- The page fetches `http://localhost:8000/api/hello`.
- `http://localhost:8000/api/health` returns the service health response.

The Docker image statically builds the Next.js frontend and serves it from
FastAPI at `/`. To run the Playwright suite against the running container,
start it with the Windows script above, then run this from `frontend/`:

```powershell
$env:PLAYWRIGHT_BASE_URL = "http://127.0.0.1:8000"
npm run test:e2e
Remove-Item Env:PLAYWRIGHT_BASE_URL
```
