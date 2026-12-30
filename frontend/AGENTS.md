# Frontend guide

## Current implementation

This directory contains a Next.js App Router frontend and is currently a
client-side Kanban demo. Its sign-in screen is a frontend-only MVP gate; it is
not backend authentication and is not connected to SQLite or AI chat yet.

- `src/app/page.tsx` renders `KanbanApp`, which gates the board behind the
  client-side demo sign-in and handles sign-out.
- `src/app/layout.tsx` sets page metadata and loads the Manrope and Space
  Grotesk fonts.
- `src/app/globals.css` imports Tailwind CSS and defines the shared color,
  surface, stroke, and shadow variables.
- `src/lib/kanban.ts` defines the `Card`, `Column`, and `BoardData` types,
  sample board data, card movement logic, and ID creation.
- `src/components/KanbanBoard.tsx` owns in-memory board state and composes the
  board columns and drag overlay; it exposes an optional sign-out action for
  the app header.
- `src/components/KanbanColumn.tsx` renders a column, its rename field, cards,
  and the add-card form.
- `src/components/KanbanCard.tsx` renders a sortable card and its remove
  action. `KanbanCardPreview.tsx` renders the drag overlay.
- `src/components/NewCardForm.tsx` collects a card title and optional details.
- Unit tests live beside source as `*.test.ts` / `*.test.tsx` files under
  `src/`. Browser tests live in `tests/kanban.spec.ts`.

The demo sign-in credentials are `user` / `password`. Sign-in state is held in
memory only and resets on reload. This is a UI gate, not server-side access
control; backend-owned sessions will replace it when integrated.

The board uses `@dnd-kit` for drag-and-drop, Tailwind CSS for styling, and
client-side React state. Its sample data has five columns and eight cards.
Cards can be created, moved, and removed; card editing is not implemented yet.

## Commands

Run these from `frontend/`:

- `npm run dev` starts the Next.js development server.
- `npm run lint` runs ESLint.
- `npm run test:unit` runs Vitest unit tests.
- `npm run test:e2e` runs Playwright browser tests; its config starts the
  frontend development server unless a server is already available.
- `npm run build` creates the statically exported site in `out/`.
- `npm run test:all` runs unit tests followed by browser tests.
- Set `PLAYWRIGHT_BASE_URL` to run browser tests against an already running
  server instead of starting the Next.js development server.

## Change guidance

- Follow the existing TypeScript, React, and component patterns; preserve the
  board's accessible labels and stable `data-testid` selectors where practical.
- Add focused tests for changed behavior using the existing Vitest/Testing
  Library or Playwright setup.
- The production target is a statically exported frontend served by FastAPI.
  Check static-export compatibility when adding Next.js features and use the
  same-origin backend API for application data.
- Do not put server credentials, including `OPENROUTER_API_KEY`, in frontend
  source, browser storage, or generated static assets.
- Preserve the project palette: yellow `#ecad0a`, blue `#209dd7`, purple
  `#753991`, navy `#032147`, and gray `#888888`.
