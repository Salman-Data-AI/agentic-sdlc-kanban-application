# AI chat response contract

`POST /api/ai/chat` requires the signed-in user's session.

The request contains the current `message` and up to 20 earlier `history`
messages. History roles may be `user` or `assistant`; the backend supplies the
authenticated user's current board separately. The request cannot select a
user or board.

The model must return a strict JSON object:

```json
{
  "answer": "I added the task and moved the release card.",
  "changes": [
    {
      "operation": "create",
      "columnId": "col-backlog",
      "title": "Review support feedback",
      "details": "Group the latest customer reports."
    },
    {
      "operation": "edit",
      "cardId": "card-1",
      "title": "Review release plan",
      "details": "Confirm the rollout checklist."
    },
    {
      "operation": "move",
      "cardId": "card-2",
      "columnId": "col-progress",
      "position": 0
    }
  ]
}
```

`changes` is always present; an empty array means the answer does not change
the board. Supported operations are:

- `create`: adds a card to the end of an existing column; the server assigns
  its ID.
- `edit`: replaces an existing card's title and details.
- `move`: moves an existing card to an existing column at the zero-based
  destination position, after removing it from its current position.

Changes are evaluated in order. The server validates the complete response and
all references against the signed-in user's current board before writing any
changes. If any operation is malformed, unsupported, or references an unknown
card or column, the whole update is rejected. The model cannot delete cards,
rename columns, or choose a user or board.

A successful response contains the user-facing `answer` and the
server-confirmed `board`. Provider failures and invalid model output do not
mutate the board. If the first structured response is malformed, the backend
retries once with a correction prompt; a second invalid response is reported
as an error. Structured output uses OpenRouter's JSON Schema response format
and requires provider routing to an endpoint that supports all request
parameters.

**Known reliability limitation:** With the current model/provider combination,
the model can still return incomplete JSON after the retry, in which case the
API returns an error and does not mutate the board. See
[problem.md](./problem.md) for reproduction evidence, the retry behavior, and
the unresolved model decision.
