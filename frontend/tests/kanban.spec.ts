import { expect, test, type Page, type Route } from "@playwright/test";
import { initialData, type BoardData } from "../src/lib/kanban";

const cloneInitialBoard = (): BoardData =>
  JSON.parse(JSON.stringify(initialData)) as BoardData;

const setupMockApi = async (page: Page) => {
  let isSignedIn = false;
  const board = cloneInitialBoard();
  let aiChatResponse: { status: number; body: unknown } = {
    status: 200,
    body: { answer: "No board changes are needed.", board },
  };
  let nextCardId = 9;

  await page.route("**/api/**", async (route: Route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const method = request.method();
    const json = (status: number, body: unknown) =>
      route.fulfill({
        status,
        contentType: "application/json",
        body: JSON.stringify(body),
      });

    if (path === "/api/auth/me" && method === "GET") {
      return isSignedIn
        ? json(200, { userId: "user", username: "user" })
        : json(401, { detail: "Authentication required" });
    }
    if (path === "/api/auth/login" && method === "POST") {
      const credentials = request.postDataJSON() as {
        username: string;
        password: string;
      };
      if (credentials.username !== "user" || credentials.password !== "password") {
        return json(401, { detail: "Invalid username or password" });
      }
      isSignedIn = true;
      return json(200, { userId: "user", username: "user" });
    }
    if (path === "/api/auth/logout" && method === "POST") {
      isSignedIn = false;
      return route.fulfill({ status: 204 });
    }
    if (!isSignedIn) {
      return json(401, { detail: "Authentication required" });
    }
    if (path === "/api/ai/chat" && method === "POST") {
      return json(aiChatResponse.status, aiChatResponse.body);
    }
    if (path === "/api/board" && method === "GET") {
      return json(200, board);
    }

    const renameMatch = path.match(/^\/api\/board\/columns\/([^/]+)$/);
    if (renameMatch && method === "PATCH") {
      const column = board.columns.find(
        (item) => item.id === decodeURIComponent(renameMatch[1])
      );
      if (!column) {
        return json(404, { detail: "Column not found" });
      }
      const update = request.postDataJSON() as { title: string };
      column.title = update.title;
      return json(200, board);
    }

    const addMatch = path.match(/^\/api\/board\/columns\/([^/]+)\/cards$/);
    if (addMatch && method === "POST") {
      const column = board.columns.find(
        (item) => item.id === decodeURIComponent(addMatch[1])
      );
      if (!column) {
        return json(404, { detail: "Column not found" });
      }
      const card = request.postDataJSON() as {
        title: string;
        details: string;
      };
      const id = `card-${nextCardId++}`;
      board.cards[id] = { id, ...card };
      column.cardIds.push(id);
      return json(200, board);
    }

    const cardMatch = path.match(/^\/api\/board\/cards\/([^/]+)$/);
    if (cardMatch && method === "PUT") {
      const cardId = decodeURIComponent(cardMatch[1]);
      const card = board.cards[cardId];
      if (!card) {
        return json(404, { detail: "Card not found" });
      }
      const update = request.postDataJSON() as {
        title: string;
        details: string;
      };
      board.cards[cardId] = { ...card, ...update };
      return json(200, board);
    }

    const moveMatch = path.match(
      /^\/api\/board\/cards\/([^/]+)\/position$/
    );
    if (moveMatch && method === "PATCH") {
      const cardId = decodeURIComponent(moveMatch[1]);
      const source = board.columns.find((column) =>
        column.cardIds.includes(cardId)
      );
      const update = request.postDataJSON() as {
        columnId: string;
        position: number;
      };
      const destination = board.columns.find(
        (column) => column.id === update.columnId
      );
      if (!source || !destination) {
        return json(404, { detail: "Card or column not found" });
      }
      source.cardIds = source.cardIds.filter((id) => id !== cardId);
      destination.cardIds.splice(update.position, 0, cardId);
      return json(200, board);
    }

    const deleteMatch = path.match(/^\/api\/board\/cards\/([^/]+)$/);
    if (deleteMatch && method === "DELETE") {
      const cardId = decodeURIComponent(deleteMatch[1]);
      delete board.cards[cardId];
      board.columns = board.columns.map((column) => ({
        ...column,
        cardIds: column.cardIds.filter((id) => id !== cardId),
      }));
      return json(200, board);
    }

    return json(404, { detail: "Not found" });
  });

  return (status: number, body: unknown) => {
    aiChatResponse = { status, body };
  };
};

const signIn = async (page: import("@playwright/test").Page) => {
  await page.goto("/");
  await page.getByLabel("Username").fill("user");
  await page.getByLabel("Password").fill("password");
  await page.getByRole("button", { name: "Sign in" }).click();
};

let configureAiChat: (status: number, body: unknown) => void;

test.beforeEach(async ({ page }) => {
  configureAiChat = await setupMockApi(page);
});

test("requires valid credentials to see the board", async ({ page }) => {
  await page.goto("/");

  await expect(page.getByLabel("Username")).toBeVisible();
  await expect(page.locator('[data-testid^="column-"]')).toHaveCount(0);
  await page.getByLabel("Username").fill("wrong");
  await page.getByLabel("Password").fill("credentials");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(
    page.getByText("Invalid username or password.", { exact: true })
  ).toBeVisible();
  await expect(page.locator('[data-testid^="column-"]')).toHaveCount(0);

  await page.getByLabel("Username").fill("user");
  await page.getByLabel("Password").fill("password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Kanban Studio" })).toBeVisible();
  await expect(page.locator('[data-testid^="column-"]')).toHaveCount(5);

  await expect(page.evaluate(() => JSON.stringify({
    local: Object.values(localStorage),
    session: Object.values(sessionStorage),
  }))).resolves.not.toContain("password");

  await page.reload();
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  await expect(page.locator('[data-testid^="column-"]')).toHaveCount(5);
});

test("signs out and returns to the sign-in screen", async ({ page }) => {
  await signIn(page);
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByLabel("Username")).toBeVisible();
  await expect(page.locator('[data-testid^="column-"]')).toHaveCount(0);
});

test("adds a card to a column", async ({ page }) => {
  await signIn(page);
  const firstColumn = page.locator('[data-testid^="column-"]').first();
  await firstColumn.getByRole("button", { name: /add a card/i }).click();
  await firstColumn.getByPlaceholder("Card title").fill("Playwright card");
  await firstColumn.getByPlaceholder("Details").fill("Added via e2e.");
  await firstColumn.getByRole("button", { name: /add card/i }).click();
  await expect(firstColumn.getByText("Playwright card")).toBeVisible();
});

test("edits a card and retains the changes after reload", async ({ page }) => {
  await signIn(page);
  const card = page.getByTestId("card-card-1");
  await card.getByRole("button", { name: "Edit Align roadmap themes" }).click();
  await card.getByLabel("Card title").fill("Updated roadmap");
  await card.getByLabel("Card details").fill("Updated planning notes.");
  await card.getByRole("button", { name: "Save changes" }).click();

  await expect(card.getByRole("heading", { name: "Updated roadmap" })).toBeVisible();
  await expect(card.getByText("Updated planning notes.")).toBeVisible();

  await page.reload();
  const reloadedCard = page.getByTestId("card-card-1");
  await expect(reloadedCard.getByRole("heading", { name: "Updated roadmap" })).toBeVisible();
  await expect(reloadedCard.getByText("Updated planning notes.")).toBeVisible();
});

test("moves a card between columns", async ({ page }) => {
  await signIn(page);
  const card = page.getByTestId("card-card-1");
  const targetColumn = page.getByTestId("column-col-review");
  await card.scrollIntoViewIfNeeded();
  const cardBox = await card.boundingBox();
  const columnBox = await targetColumn.boundingBox();
  if (!cardBox || !columnBox) {
    throw new Error("Unable to resolve drag coordinates.");
  }

  await page.mouse.move(
    cardBox.x + cardBox.width / 2,
    cardBox.y + cardBox.height / 2
  );
  await page.mouse.down();
  await page.mouse.move(
    columnBox.x + columnBox.width / 2,
    columnBox.y + 120,
    { steps: 12 }
  );
  await page.mouse.up();
  await expect(targetColumn.getByTestId("card-card-1")).toBeVisible();
});

test("keeps new cards and card moves after signing out and back in", async ({
  page,
}) => {
  await signIn(page);
  const backlog = page.getByTestId("column-col-backlog");
  await backlog.getByRole("button", { name: /add a card/i }).click();
  await backlog.getByPlaceholder("Card title").fill("Persisted card");
  await backlog.getByPlaceholder("Details").fill("Saved on the board");
  await backlog.getByRole("button", { name: /add card/i }).click();
  await expect(backlog.getByText("Persisted card")).toBeVisible();

  const card = page.getByTestId("card-card-1");
  await expect(
    card.getByRole("button", { name: "Edit Align roadmap themes" })
  ).toBeEnabled();
  const targetColumn = page.getByTestId("column-col-review");
  await card.scrollIntoViewIfNeeded();
  const cardBox = await card.boundingBox();
  const columnBox = await targetColumn.boundingBox();
  if (!cardBox || !columnBox) {
    throw new Error("Unable to resolve drag coordinates.");
  }
  await page.mouse.move(
    cardBox.x + cardBox.width / 2,
    cardBox.y + cardBox.height / 2
  );
  await page.mouse.down();
  await page.mouse.move(
    columnBox.x + columnBox.width / 2,
    columnBox.y + 120,
    { steps: 12 }
  );
  await page.mouse.up();
  await expect(targetColumn.getByTestId("card-card-1")).toBeVisible();

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByLabel("Username")).toBeVisible();
  await signIn(page);

  await expect(page.getByTestId("column-col-backlog").getByText("Persisted card")).toBeVisible();
  await expect(
    page.getByTestId("column-col-review").getByTestId("card-card-1")
  ).toBeVisible();
});

test("shows a mocked AI answer without changing the board", async ({ page }) => {
  configureAiChat(200, {
    answer: "There are two cards in Backlog.",
    board: cloneInitialBoard(),
  });
  await signIn(page);

  const input = page.getByRole("textbox", {
    name: "Message the AI assistant",
  });
  await input.fill("How many cards are in Backlog?");
  await page.getByRole("button", { name: "Send message" }).click();

  await expect(
    page.getByText("There are two cards in Backlog.")
  ).toBeVisible();
  await expect(
    page.getByTestId("column-col-backlog").getByTestId("card-card-1")
  ).toBeVisible();
});

test("renders multiple AI card changes from the returned board", async ({
  page,
}) => {
  const updatedBoard = cloneInitialBoard();
  updatedBoard.cards["card-1"] = {
    ...updatedBoard.cards["card-1"],
    title: "Roadmap refined by AI",
  };
  updatedBoard.cards["ai-card"] = {
    id: "ai-card",
    title: "Review delivery risks",
    details: "Identify blockers before release.",
  };
  updatedBoard.columns[0].cardIds.push("ai-card");
  updatedBoard.columns[0].cardIds =
    updatedBoard.columns[0].cardIds.filter((id) => id !== "card-1");
  updatedBoard.columns[4].cardIds.splice(1, 0, "card-1");
  configureAiChat(200, {
    answer: "I updated the roadmap, added a task, and moved the card.",
    board: updatedBoard,
  });
  await signIn(page);

  await page
    .getByRole("textbox", { name: "Message the AI assistant" })
    .fill("Update the roadmap and prepare a delivery risk review.");
  await page.getByRole("button", { name: "Send message" }).click();

  await expect(
    page.getByText("I updated the roadmap, added a task, and moved the card.")
  ).toBeVisible();
  await expect(
    page.getByTestId("card-card-1").getByRole("heading", {
      name: "Roadmap refined by AI",
    })
  ).toBeVisible();
  await expect(page.getByTestId("card-ai-card")).toBeVisible();
  await expect(
    page.getByTestId("column-col-done").getByTestId("card-card-1")
  ).toBeVisible();
});

test("shows AI request failures without losing the message", async ({ page }) => {
  configureAiChat(502, { detail: "OpenRouter is unavailable." });
  await signIn(page);

  const input = page.getByRole("textbox", {
    name: "Message the AI assistant",
  });
  await input.fill("Summarize the board.");
  await page.getByRole("button", { name: "Send message" }).click();

  await expect(page.getByText("OpenRouter is unavailable.", { exact: true }))
    .toBeVisible();
  await expect(input).toHaveValue("Summarize the board.");
});

test("keeps chat beside the board on wide screens and in flow on narrow screens", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1536, height: 900 });
  await signIn(page);

  const lastColumn = await page.getByTestId("column-col-done").boundingBox();
  const wideSidebar = await page
    .getByRole("complementary", { name: "AI chat" })
    .boundingBox();
  if (!lastColumn || !wideSidebar) {
    throw new Error("Unable to resolve desktop layout coordinates.");
  }
  expect(wideSidebar.x).toBeGreaterThan(lastColumn.x + lastColumn.width);

  await page.setViewportSize({ width: 390, height: 844 });

  const firstColumn = await page.getByTestId("column-col-backlog").boundingBox();
  const sidebar = await page.getByRole("complementary", {
    name: "AI chat",
  }).boundingBox();
  if (!firstColumn || !sidebar) {
    throw new Error("Unable to resolve mobile layout coordinates.");
  }

  expect(sidebar.x).toBeGreaterThanOrEqual(0);
  expect(sidebar.x + sidebar.width).toBeLessThanOrEqual(390);
  expect(sidebar.y).toBeGreaterThan(firstColumn.y + firstColumn.height);
});

test("collapsing chat widens the board and preserves messages and drafts", async ({ page }) => {
  await page.setViewportSize({ width: 1536, height: 900 });
  configureAiChat(200, { answer: "Two cards are done.", board: cloneInitialBoard() });
  await signIn(page);
  const input = page.getByRole("textbox", { name: "Message the AI assistant" });
  const column = page.getByTestId("column-col-backlog");
  const width = () => column.evaluate((node) => node.clientWidth);
  const initialWidth = await width();

  await input.fill("How many are done?");
  await page.getByRole("button", { name: "Send message" }).click();
  const answer = page.getByText("Two cards are done.");
  await expect(answer).toBeVisible();
  await input.fill("What is next?");

  const collapse = page.getByRole("button", { name: "Collapse board chat" });
  const expand = page.getByRole("button", { name: "Expand board chat" });
  await collapse.click();
  await expect(expand).toHaveAttribute("aria-expanded", "false");
  await expect(input).toBeHidden();
  await expect.poll(width).toBeGreaterThan(initialWidth + 45);
  await expand.press("Enter");
  await expect(input).toHaveValue("What is next?");
  await expect(answer).toBeVisible();
  await expect.poll(width).toBe(initialWidth);

  await page.setViewportSize({ width: 390, height: 844 });
  await collapse.click();
  await expect(input).toBeHidden();
  await expect(expand).toBeInViewport();
  await expand.click();
  await expect(input).toBeVisible();
});
