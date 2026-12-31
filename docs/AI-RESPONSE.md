# AI chat contract

`POST /api/ai/chat` requires a signed-in session. The request contains a
`message` and up to 20 earlier `history` messages with role `user` or
`assistant`. The backend supplies the signed-in user's board.

A successful response contains `answer` and the server-confirmed `board`.
Questions receive plain text from the model. No JSON envelope or tool call
is required for an answer. Text alone cannot change the board.

## Card actions

The backend sends native function definitions generated from its Pydantic
models. A response can contain up to 20 calls.

| Function | Required arguments | Effect |
| --- | --- | --- |
| `create_card` | `columnId`, `title`, `details` | Append a card with a server-generated ID. |
| `edit_card` | `cardId`, `title`, `details` | Replace the title and details. |
| `move_card` | `cardId`, `columnId`, `position` | Insert at the zero-based index after removing the card. |

The server validates arguments, references and positions against the user's
board and applies the calls in order within one transaction. Unsupported
actions, invalid references and truncated batches fail without saving changes.
If argument validation fails, the server requests one replacement batch
before any writes. It must have the same action names in the same order
and pass validation, including checks for extra arguments. After a successful update, the backend reports the
number of applied actions without a second model request.

Chat and connectivity use `recursive/flint-v1.1:free` with zero price caps
and no paid fallback. Rate limits return HTTP 429. See [problem.md](problem.md)
for the verification results.
