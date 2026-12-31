# Kanban MVP Delivery Plan

## Goal and constraints

Deliver a locally run Project Management MVP with a Next.js Kanban frontend, a
FastAPI backend, and a SQLite database, packaged as one Docker container. The
backend serves the statically exported frontend at `/`. Users sign in with the
MVP credentials `user` / `password`. The database model supports multiple
users, while each user has one board. An AI chat sidebar uses OpenRouter with
`recursive/flint-v1.1:free` to answer questions and call card tools.
Parts 8-10 record the original implementation. The approved free-only
revision is documented in [problem.md](problem.md).

Keep the implementation limited to these requirements. Preserve the existing
frontend's visual direction and the supplied color palette. Keep
`OPENROUTER_API_KEY` on the server; do not include it in frontend assets,
responses, logs, or source control. MVP credentials are not production
authentication.

## Working agreements

- Work through the parts in order. Check off a task only when it is implemented
  and its listed verification passes.
- Before implementation, the user reviews and approves this plan.
- Before database implementation, the user reviews and approves the proposed
  JSON schema and database approach in Part 5.
- Resolve any changed scope or material design choice with the user before
  proceeding past the relevant approval gate.
- Follow the applicable `AGENTS.md` instructions in the repository, including
  the frontend, backend, and scripts directory guidance.
- Run targeted checks while developing and the relevant combined test/build
  checks at each part's exit.
- Keep test data deterministic. Mock external AI network calls in automated
  tests; use a live OpenRouter call only for the explicitly listed manual
  connectivity check.

## Part 1: Detailed plan and frontend documentation

- [x] Expand this plan with implementation checklists, tests, success criteria,
  and approval gates for all parts.
- [x] Inspect the current frontend and document its structure and commands in
  `frontend/AGENTS.md`.
- [x] User reviews and approves this plan before implementation begins.

**Tests and verification**

- [x] Confirm the plan covers each requested delivery part, its tests, and its
  success criteria.
- [x] Confirm the frontend guidance reflects the existing source tree and
  available test commands.

**Success criteria**

- Each subsequent part has concrete, verifiable completion criteria.
- No application, infrastructure, or runtime code is implemented before the
  user approves the plan.

## Part 2: Docker and FastAPI scaffold

- [x] Add a backend Python project managed with `uv`, with FastAPI application
  startup and a health endpoint.
- [x] Add a minimal static HTML root page and a small example API route so the
  container can demonstrate both static serving and API access before the
  Next.js export is integrated.
- [x] Add a Docker build for the FastAPI scaffold and package its sample page
  and API for one-container local use.
- [x] Configure FastAPI to serve the sample page at `/`, while keeping API
  routes distinct from frontend routes.
- [x] Add cross-platform start and stop scripts under `scripts/` for macOS,
  Windows, and Linux. Document their expected Docker prerequisite and usage in
  `docs/RUNNING.md`.
- [x] Pass the root `.env` values to the container at runtime without baking
  secrets into the image or static output. Return a clear configuration error
  from AI operations when the AI key is missing; the non-AI app should remain
  usable without it.
- [x] Confirm the SQLite file will later reside on a persistent Docker volume;
  do not add database behavior in this part.

**Tests and verification**

- [x] Backend unit test: health route returns a successful status and expected
  response.
- [x] Backend unit test: example API route returns its documented response.
- [x] Validate Docker Compose configuration without requiring a running
  container.
- [x] Build the Docker image and verify the container starts.
- [x] Smoke test the root page, API routes, and static assets through the
  published local port.
- [x] Exercise start and stop scripts on the available host platform; review
  the scripts for correct platform-specific commands on the other platforms.
- [x] Verify the built image contains no `OPENROUTER_API_KEY`.

**Success criteria**

- One documented command or platform script starts the container locally.
- The container serves the sample page at `/` and the sample API responds.
- The service can be stopped using its matching platform script.
- Docker build, backend tests, and container smoke tests pass.

**Verification:** Backend tests (4 passed), Docker Compose configuration and
lockfile validation, Docker image build/start, root/API/static-asset smoke
tests, Windows PowerShell syntax and live start/stop script checks, Git Bash
syntax checks, and image configuration secret check all passed. macOS/Linux
script execution was not available on this Windows host.

## Part 3: Serve the existing frontend

- [x] Configure Next.js for static export compatible with FastAPI static
  serving; avoid Next.js runtime-only features that static export cannot use.
- [x] Update the Docker build to build the frontend as a static export and
  package it with the FastAPI service.
- [x] Replace the temporary root HTML with the built Kanban frontend at `/`.
- [x] Preserve the existing demo board appearance, five columns, rename,
  drag-and-drop, add-card, and remove-card interactions.
- [x] Keep frontend and API paths compatible with the single-container local
  deployment.

**Tests and verification**

- [x] Run frontend unit tests, lint, and production build/static export.
- [x] Run existing Playwright tests against the built frontend served by the
  backend, not only the Next.js development server.
- [x] Smoke test `/`, frontend assets, and the example API from the running
  container.

**Success criteria**

- The production container serves the existing Kanban demo at `/` with working
  assets and interactions.
- Frontend checks and container-based browser tests pass.

**Verification:** Frontend lint, six frontend unit tests, five backend tests,
static export build, three Playwright tests against the rebuilt Docker-served
production site, and container smoke tests for the root, a generated frontend
asset, and both API routes all passed. Docker image installation reported 28
npm advisories (1 low, 7 moderate, 14 high, 6 critical); dependency remediation
is outside this part's scope.

## Part 4: MVP sign-in experience

- [x] Add a sign-in screen using the exact MVP username and password
  (`user` / `password`).
- [x] Keep unauthenticated users on the sign-in screen; show the board after a
  successful sign-in and provide a sign-out action.
- [x] In this frontend-only phase, treat the gate as demo UX only, not as
  backend authorization. Replace it with backend-owned login/session handling
  when the API is implemented in Part 6.
- [x] Do not persist the password in browser storage.

**Tests and verification**

- [x] Unit tests cover correct credentials, incorrect credentials, sign-out,
  and the signed-out default.
- [x] Playwright tests verify the board is gated, invalid credentials do not
  reveal it, valid credentials reveal it, and sign-out returns to sign-in.
- [x] Run frontend lint, unit tests, production export, and the browser tests
  against the Docker-served app.

**Success criteria**

- The demo UI requires the specified credentials to reach the board and can be
  signed out of.
- The frontend-only gate is explicitly replaced by server-checked identity
  before backend board data is exposed.

**Verification:** Frontend lint, static export build, eight unit tests, and
four Playwright tests against the Docker-served production site passed. Browser
coverage includes signed-out default, rejection of invalid credentials,
successful sign-in, sign-out, reload returning to sign-in, and absence of the
password from browser storage. Five backend regression tests also pass. The
reload-to-sign-in behavior describes this frontend-only phase; Part 7 replaces
it with the backend-owned session, which survives a reload.

## Part 5: Database schema proposal and approval

- [x] Propose a JSON schema in `docs/kanban-schema.json` for users, each user's
  single board, the fixed ordered columns with editable names, and cards with
  their content and column/order.
- [x] Document the SQLite approach, schema relationships, initialization
  behavior, and persistence location in `docs/DATABASE.md`.
- [x] Ensure the proposal supports multiple users without adding multiple
  boards per user or unrelated product features.
- [x] Present the JSON schema and database approach to the user and obtain
  explicit approval before implementing database code.

**Tests and verification**

- [x] Validate the JSON file parses and conforms to the schema format chosen
  in the proposal.
- [x] Review that the proposal represents all frontend board operations:
  rename columns, create/edit/delete cards, and move/reorder cards.
- [x] Review that user-to-board cardinality is one-to-one and column ordering
  and card placement are representable.

**Success criteria**

- The schema and database approach are recorded in `docs/`.
- No database implementation begins until the user approves the proposal.

**Status:** Approved by the user before Part 6 implementation.

## Part 6: Backend board and session APIs

- [x] Implement the approved SQLite schema and create/initialize the database
  automatically when it does not exist.
- [x] Store the database on the persistent Docker volume configured in Part 2.
- [x] Implement backend-owned login and logout/session handling for the MVP
  credentials. Resolve the current user on the server; do not trust a
  user-supplied ID to authorize board access.
- [x] Implement API operations to read and update the signed-in user's board,
  including column renames and card create, edit, delete, move, and reorder.
- [x] Validate request data and return clear client errors for invalid input
  and unauthorized requests.
- [x] Seed a new user's board with the existing demo board content on initial
  creation, without resetting an existing board.

**Tests and verification**

- [x] Backend unit tests cover first-run database creation, repeat startup,
  user/board association, and persistence across database connections.
- [x] API tests cover login success/failure, logout, unauthenticated access,
  and board isolation between users.
- [x] API tests cover board reads and each supported board mutation, including
  invalid identifiers and malformed input.
- [x] Run backend lint/type checks if configured, and the full backend test
  suite against a temporary test database.
- [x] Verify the deployed container retains board data across container
  restarts when its volume is retained.

**Success criteria**

- A new installation creates its database and a demo board on first signed-in
  use; subsequent reads and writes persist.
- A signed-in user can access only their own board.
- Backend tests and persistence smoke tests pass.

**Implementation and verification:** SQLite is initialized automatically,
and the retained Docker volume stores the board. The backend has signed
session routes and authenticated board read/mutation routes; API authorization
uses the session user. The full backend suite passed (12 tests), and the
container retained the board across a restart with its volume intact.

## Part 7: Connect the frontend to the backend

- [x] Replace frontend-only authentication with the Part 6 backend session
  flow.
- [x] Load the signed-in user's board from the API and display loading and
  error states without silently substituting demo data.
- [x] Send column rename, card creation/deletion, and drag-and-drop move/order
  changes to the API.
- [x] Send card edits to the API.
- [x] Add a card-editing interaction for a card's title and details.
- [x] Keep the UI consistent with confirmed server state and show actionable
  feedback when a save fails.
- [x] Keep the frontend build statically exportable; use same-origin API
  requests to the FastAPI service.

**Tests and verification**

- [x] Frontend unit tests cover API-backed loading, mutations including card
  edits, errors, and authentication transitions using mocked HTTP responses.
- [x] Integration/browser tests run frontend and backend together and cover
  sign-in, board loading, rename, card operations including edits,
  drag-and-drop, sign-out, and persistence after reload.
- [x] Run frontend lint, unit tests, production export, backend tests, and
  Docker-based integration tests.

**Success criteria**

- The app displays and updates server-persisted board data; refreshing or
  restarting the app does not lose saved changes.
- Failed requests are visible to the user and do not appear as successful
  saves.

**Bug reproduced and resolved:** Before this integration, signing in only
changed frontend state, and `KanbanBoard` initialized from the hard-coded demo
board. Adding or moving a card changed only local React state; signing out
unmounted the board and discarded those changes. The frontend now checks the
backend session, loads the signed-in user's board from the API, and sends
mutations to FastAPI. Successful responses replace the displayed board with
the server-confirmed snapshot; failures remain visible and unsaved card input
is retained. Column title edits are submitted on blur or Enter instead of
sending one request per keystroke, and board controls are disabled while a
mutation is pending.

**Verification:** Eleven frontend unit tests passed; the mocked Playwright
suite passed (six tests). The live Docker browser test created and edited a
card, moved a card, renamed a column, reloaded, signed out, and signed in again;
each change remained present. The live test cleanup restored the board.
Frontend lint, the TypeScript-checked static export build, and the production
Docker build passed. Backend regression tests (12) passed in Part 6.

## Part 8: OpenRouter connectivity

- [x] Add a backend-only OpenRouter client using `OPENROUTER_API_KEY` from the
  runtime environment and the model `openai/gpt-oss-120b`.
- [x] Confirm the model and OpenRouter support the structured-output mechanism
  planned for Part 9 before relying on it.
- [x] Keep network calls and credentials out of frontend code and responses.
- [x] Add a minimal backend AI connectivity operation for the requested `2+2`
  check; keep it separate from board-changing chat behavior.

**Tests and verification**

- [x] Unit tests mock the OpenRouter response and cover success, provider
  errors, transport failures, truncation, timeouts, and missing-key
  configuration without requiring network access.
- [x] With a valid local key, manually call the connectivity operation and
  verify the model returns the answer `4`.
- [x] Check container logs, responses, and built frontend assets for accidental
  API key exposure.

**Root cause and fix:** The model used all 32 completion tokens for reasoning;
OpenRouter returned HTTP 200 with `finish_reason: "length"` and no answer
content. The client now requests low reasoning effort and 512 completion
tokens, and reports truncated responses explicitly.

**Verification:** Backend tests passed (23). The Docker connectivity route
returned the exact answer `4` with the recharged account. The runtime key was
present without being printed; the container logs, API response, and exported
frontend assets contained no key.

**Structured-output compatibility:** OpenRouter's live endpoint metadata lists
`structured_outputs` and `response_format` for multiple providers serving
`openai/gpt-oss-120b`. Because support is endpoint-specific, Part 9 must include
`response_format` and set `provider.require_parameters` to `true` when it
depends on structured output. See the [OpenRouter structured outputs
guide](https://openrouter.ai/docs/guides/features/structured-outputs) and the
[model endpoint metadata](https://openrouter.ai/api/v1/models/openai/gpt-oss-120b/endpoints).

**Success criteria**

- The manual live connectivity check succeeds using the configured model.
- Automated AI client tests pass with no live provider dependency, and
  provider failures are reported rather than converted into success responses.

## Part 9: Board-aware structured AI responses

- [x] Define and document the structured response contract: a user-facing
  answer and an optional, validated set of board changes for card create,
  edit, and move operations in [AI-RESPONSE.md](./AI-RESPONSE.md).
- [x] Send the current user's board, question, and conversation history to the
  backend AI call for each chat request.
- [x] Validate model output on the server before applying changes; reject
  malformed or unsupported operations without partially applying the update.
- [x] Apply valid changes only to the current user's board and return the
  answer plus the resulting board state.
- [x] Keep board-changing operations within the stated AI card-management
  scope; do not allow the model to choose a user or access another user's
  board.

**Tests and verification**

- [x] Backend tests mock valid answers with no changes, each supported card
  change, multiple changes, malformed output, invalid references, provider
  failure, and unauthorized access.
- [x] Verify invalid or partially invalid model output does not mutate the
  board.
- [x] Verify the request includes the current board and supplied conversation
  history, and never includes another user's data.
- [x] Run backend tests and an end-to-end mocked AI request through the
  container.

**Success criteria**

- Chat responses always provide a user-facing answer and apply only valid,
  authorized optional board changes.
- Board state remains unchanged when AI output is invalid or the provider
  fails.

**Verification:** All 34 backend tests passed in the rebuilt Docker image,
including mocked chat requests, board isolation, multi-operation changes,
invalid-output atomicity, provider failures, and unauthenticated access. The
running container returned `{"status":"ok"}` from `/api/health`; an
unauthenticated chat request returned HTTP 401. The AI response contract is
documented in [AI-RESPONSE.md](./AI-RESPONSE.md).

## Part 10: AI chat sidebar

- [x] Add a sidebar chat widget to the board with a message list, input, and
  submit action consistent with the existing visual style and color palette.
- [x] Send the question and conversation history to the Part 9 backend
  endpoint; render the returned user-facing response.
- [x] Show request-in-progress and error states, and prevent duplicate sends
  while a request is pending.
- [x] When the response includes board changes, update the displayed board
  from the returned server state without requiring a page reload.
- [x] Keep the sidebar usable at the app's supported viewport sizes and avoid
  obscuring the board on narrow screens.

**Tests and verification**

- [x] Frontend unit tests cover message submission, conversation rendering,
  pending/error states, and board refresh after an AI update.
- [x] Playwright tests cover a mocked AI response with no board change, one
  with multiple card changes, and a failed request.
- [x] Run frontend lint/unit tests, backend tests, production build, and full
  container-based browser integration tests.
- [x] Perform a manual end-to-end check with a configured OpenRouter key.

**Success criteria**

- A signed-in user can chat about their own board and see valid AI card
  changes appear immediately.
- All required automated tests pass and the manual AI-backed flow works in the
  local Docker deployment.

**Verification:** Frontend lint passed; all 14 frontend unit tests passed; the
static production build passed; all 34 backend tests passed in Docker; and all
10 mocked Playwright browser tests passed against the Docker-served app. Browser
coverage includes no-change responses, multiple card changes, provider errors,
and wide/narrow layouts. The live OpenRouter UI check returned a valid answer
and left a disposable board unchanged; a separate live create-card request
also returned a valid structured response and changed only its disposable
board. Live diagnostics found HTTP 200 responses with `finish_reason=stop`
that were still malformed: one omitted required JSON fields, while create/move
responses used incompatible `type`, nested `card`, and `toIndex` fields. The
system prompt now spells out the exact operation object shapes and gives
examples for each. The backend retries once when a model response fails
validation. Replaying the captured incomplete response followed by a live
retry returned HTTP 200 and left the disposable board unchanged. The question
and create-card flows pass against the live endpoint.

**Free-only revision:** The original JSON response requirement was removed.
The new route passed six consecutive live status questions and the full
automated suite. A complete live run after the latest tool validation
change remains pending. See [problem.md](./problem.md).

## Completion

- [ ] All parts and their success criteria are complete; Part 10's live AI
  reliability criterion remains unresolved (see [problem.md](./problem.md)).
- [x] The documented platform scripts and Docker workflow have been exercised
  on the available host platform.
- [x] Final verification covers frontend, backend, and container integration;
  remaining platform-specific limitations are reported to the user.

**Original verification:** Frontend lint, 14 frontend unit tests, the static
production build, 34 backend tests, and all 10 mocked Playwright tests against
the Docker-served app passed. Live OpenRouter requests succeeded on some
attempts but failed intermittently on others; the focused retry test passed,
but the user's subsequent report shows the live issue persists. The main
Docker app is running and `/api/health` responds successfully.

**Platform note:** Windows scripts and Docker were exercised on this host.
macOS/Linux script execution was unavailable on Windows; see Part 2 for the
script review and verification details.
