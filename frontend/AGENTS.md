# Frontend guide

## Current implementation

This directory contains the statically exported Next.js App Router frontend.
Authentication and board data use same-origin FastAPI endpoints; the browser
does not persist credentials or board data locally.

- `src/app/page.tsx` renders `KanbanApp`, which checks the backend session and
  handles login and logout.
- `src/app/layout.tsx` sets page metadata and loads the Manrope and Space
  Grotesk fonts.
- `src/app/globals.css` imports Tailwind CSS and defines shared color, surface,
  stroke, and shadow variables.
- `src/lib/kanban.ts` defines the board types, seed-shaped demo data, and card
  movement logic.
- `src/lib/api.ts` makes typed same-origin requests to the backend session and
  board APIs.
- `src/components/KanbanBoard.tsx` loads the signed-in user's board from the
  API and applies only server-confirmed changes. Load and save failures are
  shown in the UI.
- `src/components/KanbanColumn.tsx` renders a column, its rename field, cards,
  and the add-card form.
- `src/components/KanbanCard.tsx` renders sortable cards, inline title/details
  editing, and their remove action. `KanbanCardPreview.tsx` renders the drag
  overlay.
- `src/components/NewCardForm.tsx` collects a card title and optional details.
- `src/components/AiChatSidebar.tsx` sends authenticated board questions and
  displays assistant responses and confirmed board updates.
- Unit tests live beside source as `*.test.ts` / `*.test.tsx` files under
  `src/`. Browser tests live in `tests/`.

The MVP credentials are `user` / `password`; the backend owns the signed
session cookie. Board changes are stored in SQLite by the backend. AI chat is
available to signed-in users and uses the server's board-aware chat endpoint.

The board uses `@dnd-kit` for drag-and-drop, Tailwind CSS for styling, and
React state for the current server response. Its initial database seed has five
columns and eight cards. Columns can be renamed; cards can be created, edited,
moved, and removed.

## Commands

Run these from `frontend/`:

- `npm run dev` starts the Next.js development server.
- `npm run lint` runs ESLint.
- `npm run test:unit` runs Vitest unit tests.
- `npm run test:e2e` runs Playwright browser tests; its config starts the
  frontend development server unless a server is already available. Most
  browser tests use a mocked API.
- `npm run build` creates the statically exported site in `out/`.
- `npm run test:all` runs unit tests followed by browser tests.
- Set `PLAYWRIGHT_BASE_URL` to run tests against an already running server
  instead of starting the Next.js development server.
- `PLAYWRIGHT_BASE_URL=http://127.0.0.1:8000 npm run test:e2e -- tests/persistence.live.spec.ts`
  runs the live Docker persistence test.

## Change guidance

- Follow the existing TypeScript, React, and component patterns; preserve the
  board's accessible labels and stable `data-testid` selectors where practical.
- Add focused tests for changed behavior using the existing Vitest/Testing
  Library or Playwright setup.
- Keep the production target statically exportable and use the same-origin API
  for application data.
- Do not put server credentials, including `OPENROUTER_API_KEY`, in frontend
  source, browser storage, or generated static assets.
- Preserve the project palette: yellow `#ecad0a`, blue `#209dd7`, purple
  `#753991`, navy `#032147`, and gray `#888888`.
