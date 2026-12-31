# OpenRouter structured-response reliability

## Free-only revision on fix/chatbox

The previous route parsed every answer as JSON. On a disposable SQLite
board I replayed the incomplete response below twice, once for the initial
request and once for its corrective retry.

```text
{"answer":"Current status is on track.","changes":
```

The original authenticated route returned HTTP 502 with
`OpenRouter returned an invalid structured response.` and the board stayed
unchanged. This reproduces the parser failure. The original paid model was
not called. With the original request parameters, free Gemma returned
HTTP 404 (no compatible endpoint) and free GLM returned HTTP 429.

### Fix

Chat now accepts plain text. Only native tool arguments go through card
validation. The backend applies the entire batch in one transaction and
confirms the number of actions. No corrective JSON retry is required.
See [AI-RESPONSE.md](AI-RESPONSE.md).

The selected model is `recursive/flint-v1.1:free`. The app sets maximum
prompt, completion and request prices to zero and specifies no paid fallback.
During selection, both free Gemma variants returned 429 and Nemotron
Lightning created only one of two requested cards. Flint handled both.
Free capacity can still be rate limited. A successful model response also
cannot guarantee that the model understood every instruction.

### Verification

An initial Flint run gave the right Review count (1) and then contradicted
it by saying Review was empty. The backend now supplies a summary computed
from the actual board and asks for just that summary on concise status queries.

The first run returned 20 HTTP 200 responses and matched the expected
SQLite board after every turn, including three creates, two edits, three
moves and two double creates. The contradictory answer prevents counting
that run as a pass.

The next run answered the exact question correctly six times. Example:

> 8 cards total (Backlog: 2, Discovery: 1, In Progress: 2, Review: 1, Done: 2).

All four follow-up questions about Review, Done, Discovery and Backlog
matched the seeded board. Request 11 created Draft FAQ. Request 12
(Test login) returned HTTP 502 during tool validation, before any write.
The raw failed arguments were not captured. Both creations succeeded on
repetition. The backend now retries malformed arguments once and requires
the same ordered action names. This retry is covered by a mocked test.

After the retry change the exact question again returned correct totals
and Test login was created once in Backlog with empty details. Both
requests succeeded on the first attempt. All successful live calls
reported zero cost. OpenRouter reported 10 of 50 free requests left. A fresh 20/20 run is still pending. Automated checks
passed (40 backend, 14 frontend, 10 mocked browser tests, lint, Docker build
and health check).

### Repeat after the free quota resets

From the repository root with the current image built, run in PowerShell:

```powershell
docker compose run --rm --no-deps -v "${PWD}/backend/tests:/app/backend/tests:ro" app python -m tests.live_chat
```

The manual check uses a temporary database. It checks every saved board
and prints the answers for factual review. Allow at least 20 free requests
plus room for any retries.

## Original incident (historical)

## User-visible problem

The user asked:

> what's the current status of the project. Be concise in your answer.

The AI chat displayed the generic structured-response error and retained the
question in its input. The backend rejected the response, so it did not update
the board.

## Reproduction and evidence

All provider calls below used the configured key without displaying it and
used disposable SQLite databases, not the user's persisted board.

- Repeated the exact question through the authenticated chat API four times.
  Two requests returned HTTP 200 and two returned HTTP 502.
- The two failed responses contained incomplete JSON ending at `"changes":`.
  Pydantic reported `json_invalid` / `EOF while parsing a value`.
- Direct OpenRouter inspection showed HTTP 200 and
  `finish_reason=stop`; one malformed response used only 71 completion tokens
  with `max_tokens=2048`. This was not the configured token limit being
  exhausted.
- JSON-object response mode also failed to eliminate the issue: one of three
  direct requests returned incomplete JSON.
- Other earlier malformed outputs used a different operation format, such as
  `type` with a nested `card`, or `type: "moveCard"` with `toIndex`, instead
  of the API's `operation`, flat card fields, and `position` contract.
- The user later reported seeing the same error after the retry change. This
  demonstrates that the mitigation below does not eliminate the failure.

## Changes made

1. Added explicit JSON examples for the required top-level fields and each
   supported `create`, `edit`, and `move` operation in the system prompt.
2. Added one corrective retry when Pydantic rejects the first model response.
   The retry includes the rejected response and asks the model to start over
   with a complete object.
3. Kept server validation strict. The backend applies no changes until a
   response validates; a second invalid response still returns HTTP 502.
   Malformed output is not silently treated as an empty change set.

The retry implementation is in `backend/app/main.py`; the response schema and
prompt are in `backend/app/ai.py`. The API contract is documented in
`AI-RESPONSE.md`.

## Verification performed

- Reproduced the exact question's intermittent HTTP 502 response before the
  retry change.
- The focused test `test_chat_retries_an_incomplete_structured_response`
  passed. It supplies a malformed first response, then a valid response, and
  verifies that the board is unchanged for a no-change answer.
- Replayed a captured malformed response through the route, followed by a
  live OpenRouter retry. That request returned HTTP 200 and left the
  disposable board unchanged.
- Rebuilt the Docker app and confirmed `/api/health` returned `ok`.
- The full backend suite was not rerun after adding the retry; it had passed
  before that change. A full suite was intentionally avoided for this narrow
  fix.

The successful replay verified that a retry can recover one malformed
response. It did not establish that retries are reliable across provider
responses. The user's subsequent report is the counterexample.

## Failure mode and remaining decision

The model/provider sometimes stops generation in the middle of a JSON object
while reporting `finish_reason=stop`. The OpenRouter client currently returns
message content without exposing `finish_reason` to the route. Pydantic then
rejects the content, and the UI receives a generic 502. A single retry can
also receive another malformed response.

Prompt changes and changing from JSON Schema to JSON-object mode did not make
the behavior reliable. Increasing `max_tokens` is not supported by the
observed evidence: the malformed response used far fewer tokens than the
limit.
