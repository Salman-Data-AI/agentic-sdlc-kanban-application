# Kanban Studio

Track a project on one board with five renamable columns. Drag cards between stages, edit their details, or ask the optional AI assistant to update several cards at once.

![Kanban Studio with five project columns and the collapsible Board chat sidebar](docs/images/kanban-studio-chatbot.png)

## Run locally

Start Docker with Compose enabled, then run this command from the repository root.

```sh
docker compose up --build --detach
```

Open [Kanban Studio](http://localhost:8000/) and sign in with **`user`** and **`password`**. These fixed credentials are for local demos only. The board works without an AI key.

Run `docker compose down` to stop the app. The `kanban-data` volume keeps your board between runs.

<details>
<summary>Preview the sign-in screen and sample board</summary>

<img src="docs/images/kanban-studio-sign-in.png" alt="Kanban Studio username and password form" width="320">

![Project header showing the five workflow stages](docs/images/single-board-kanban-1.png)

![Sample cards organized across Backlog, Discovery, In Progress, Review and Done](docs/images/single-board-kanban-2.png)

</details>

## Try board chat

Add your OpenRouter key to a `.env` file in the repository root, then run `docker compose up --detach` to apply the change.

```dotenv
OPENROUTER_API_KEY=your_key_here
```

Try asking **“What’s in Review?”** or **“Create two cards in Backlog called Draft FAQ and Test login.”** Use the arrow to hide the sidebar without losing your conversation or draft.

Chat uses a free OpenRouter model with no paid fallback. **Use demo data only.** Sending a message shares the current board and recent chat history with the AI provider.

## Architecture

![The browser communicates with FastAPI in one Docker container. FastAPI reads and writes SQLite on a persistent volume and calls OpenRouter for AI requests.](docs/architecture.png)

FastAPI serves the static Next.js frontend and the API from the same origin. A signed session identifies the board owner. For card changes, FastAPI validates every AI tool call before saving the entire batch in one SQLite transaction.

[Scalable diagram](docs/architecture.svg) · [Setup and scripts](docs/RUNNING.md) · [Database design](docs/DATABASE.md) · [Chat API](docs/AI-RESPONSE.md)
