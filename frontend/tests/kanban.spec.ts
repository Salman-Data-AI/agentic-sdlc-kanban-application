import { expect, test, type Page, type Route } from "@playwright/test";
import { initialData, type BoardData } from "../src/lib/kanban";

const cloneInitialBoard = (): BoardData =>
  JSON.parse(JSON.stringify(initialData)) as BoardData;

const setupMockApi = async (page: Page) => {
  let isSignedIn = false;
  const board = cloneInitialBoard();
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
};

const signIn = async (page: import("@playwright/test").Page) => {
  await page.goto("/");
  await page.getByLabel("Username").fill("user");
  await page.getByLabel("Password").fill("password");
  await page.getByRole("button", { name: "Sign in" }).click();
};

test.beforeEach(async ({ page }) => {
  await setupMockApi(page);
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

test("moves a card between columns", async ({ page }) => {
  await signIn(page);
  const card = page.getByTestId("card-card-1");
  const targetColumn = page.getByTestId("column-col-review");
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
  const targetColumn = page.getByTestId("column-col-review");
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
