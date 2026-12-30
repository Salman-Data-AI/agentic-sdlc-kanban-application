import { expect, request, test } from "@playwright/test";
import type { BoardData } from "../src/lib/kanban";

test("persists a created card and a move across sign-out and sign-in on the live API", async ({
  page,
}) => {
  test.skip(
    process.env.PLAYWRIGHT_BASE_URL === undefined,
    "This integration test requires the Docker-served app."
  );

  await page.goto("/");
  await page.getByLabel("Username").fill("user");
  await page.getByLabel("Password").fill("password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByTestId("column-col-backlog")).toBeVisible();

  const startingBoard = await page.evaluate(async () => {
    const response = await fetch("/api/board");
    if (!response.ok) {
      throw new Error(`Failed to read starting board: ${response.status}`);
    }
    return (await response.json()) as BoardData;
  });
  const sourceColumn = startingBoard.columns.find((column) =>
    column.cardIds.includes("card-1")
  );
  if (!sourceColumn) {
    throw new Error("The seeded card is missing from the board.");
  }
  const originalPosition = sourceColumn.cardIds.indexOf("card-1");
  const originalColumnTitle = startingBoard.columns[0].title;
  const renamedColumnTitle = `Triage ${Date.now()}`;
  const title = `Live persistence ${Date.now()}`;
  const editedTitle = `${title} edited`;
  const cleanupApi = await request.newContext({
    baseURL: process.env.PLAYWRIGHT_BASE_URL ?? "http://127.0.0.1:8000",
  });

  try {
    const backlog = page.getByTestId("column-col-backlog");
    await backlog.getByRole("button", { name: /add a card/i }).click();
    await backlog.getByPlaceholder("Card title").fill(title);
    await backlog.getByPlaceholder("Details").fill("Verify SQLite persistence");
    await backlog.getByRole("button", { name: /add card/i }).click();
    await expect(backlog.getByText(title)).toBeVisible();
    await expect(
      backlog.getByRole("button", { name: /add a card/i })
    ).toBeEnabled();

    const newCard = page.locator('[data-testid^="card-"]').filter({
      hasText: title,
    });
    const newCardId = await newCard.getAttribute("data-testid");
    if (!newCardId) {
      throw new Error("Unable to resolve the created card.");
    }
    const cardToEdit = page.getByTestId(newCardId);
    await cardToEdit.getByRole("button", { name: `Edit ${title}` }).click();
    await cardToEdit.getByLabel("Card title").fill(editedTitle);
    await cardToEdit.getByLabel("Card details").fill("Updated SQLite notes");
    const editResponse = page.waitForResponse(
      (response) =>
        response.url().includes("/api/board/cards/") &&
        response.request().method() === "PUT"
    );
    await cardToEdit.getByRole("button", { name: "Save changes" }).click();
    expect((await editResponse).status()).toBe(200);
    await expect(cardToEdit.getByText(editedTitle)).toBeVisible();

    const card = page.getByTestId("card-card-1");
    const target = page.getByTestId("column-col-review");
    const moveResponse = page.waitForResponse(
      (response) =>
        response.url().includes("/api/board/cards/card-1/position") &&
        response.request().method() === "PATCH",
      { timeout: 10_000 }
    );
    const cardBox = await card.boundingBox();
    const targetBox = await target.boundingBox();
    if (!cardBox || !targetBox) {
      throw new Error("Unable to resolve drag coordinates.");
    }
    await page.mouse.move(
      cardBox.x + cardBox.width / 2,
      cardBox.y + cardBox.height / 2
    );
    await page.mouse.down();
    await page.mouse.move(
      targetBox.x + targetBox.width / 2,
      targetBox.y + 120,
      { steps: 12 }
    );
    await page.mouse.up();
    expect((await moveResponse).status()).toBe(200);
    await expect(target.getByTestId("card-card-1")).toBeVisible();

    const columnTitle = backlog.getByLabel("Column title");
    await columnTitle.fill(renamedColumnTitle);
    const renameResponse = page.waitForResponse(
      (response) =>
        response.url().endsWith("/api/board/columns/col-backlog") &&
        response.request().method() === "PATCH"
    );
    await columnTitle.press("Enter");
    expect((await renameResponse).status()).toBe(200);

    await page.reload();
    await expect(
      page.getByTestId("column-col-backlog").getByLabel("Column title")
    ).toHaveValue(renamedColumnTitle);
    await expect(
      page.getByTestId("column-col-backlog").getByText(editedTitle)
    ).toBeVisible();
    await expect(
      page.getByTestId("column-col-backlog").getByText("Updated SQLite notes")
    ).toBeVisible();
    await expect(
      page.getByTestId("column-col-review").getByTestId("card-card-1")
    ).toBeVisible();

    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page.getByLabel("Username")).toBeVisible();
    await page.getByLabel("Username").fill("user");
    await page.getByLabel("Password").fill("password");
    await page.getByRole("button", { name: "Sign in" }).click();

    await expect(
      page.getByTestId("column-col-backlog").getByLabel("Column title")
    ).toHaveValue(renamedColumnTitle);
    await expect(
      page.getByTestId("column-col-backlog").getByText(editedTitle)
    ).toBeVisible();
    await expect(
      page.getByTestId("column-col-backlog").getByText("Updated SQLite notes")
    ).toBeVisible();
    await expect(
      page.getByTestId("column-col-review").getByTestId("card-card-1")
    ).toBeVisible();
  } finally {
    try {
      const login = await cleanupApi.post("/api/auth/login", {
        data: { username: "user", password: "password" },
      });
      if (!login.ok()) {
        throw new Error(`Cleanup login failed: ${login.status()}`);
      }

      const boardResponse = await cleanupApi.get("/api/board");
      if (!boardResponse.ok()) {
        throw new Error(`Cleanup board read failed: ${boardResponse.status()}`);
      }
      const board = (await boardResponse.json()) as BoardData;
      const testCard = Object.values(board.cards).find(
        (card) => card.title === title || card.title === editedTitle
      );
      if (testCard) {
        const deletion = await cleanupApi.delete(
          `/api/board/cards/${encodeURIComponent(testCard.id)}`
        );
        if (!deletion.ok()) {
          throw new Error(`Cleanup card deletion failed: ${deletion.status()}`);
        }
      }

      const move = await cleanupApi.patch("/api/board/cards/card-1/position", {
        data: { columnId: sourceColumn.id, position: originalPosition },
      });
      if (!move.ok()) {
        throw new Error(`Cleanup card move failed: ${move.status()}`);
      }

      const rename = await cleanupApi.patch("/api/board/columns/col-backlog", {
        data: { title: originalColumnTitle },
      });
      if (!rename.ok()) {
        throw new Error(`Cleanup column rename failed: ${rename.status()}`);
      }
    } finally {
      await cleanupApi.dispose();
    }
  }
});
