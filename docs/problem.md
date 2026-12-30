# OpenRouter structured-response reliability

## Status

**Unresolved.** The signed-in AI chat can still show `OpenRouter returned an
invalid structured response.` The selected model is still
`openai/gpt-oss-120b`; no model change has been made.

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

The current model/provider combination has not been shown to meet the live
reliability requirement. The next decision is whether to select another model
and verify it against the same status question plus create, edit, and move
requests, or to choose a different response-generation design. No alternative
model has been selected or tested yet. Part 10's implementation and mocked
tests are complete, but its live AI reliability criterion remains unresolved.
