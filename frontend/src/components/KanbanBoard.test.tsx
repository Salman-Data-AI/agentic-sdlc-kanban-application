import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  createCard,
  deleteCard,
  getBoard,
  renameColumn,
} from "@/lib/api";
import { initialData, type BoardData } from "@/lib/kanban";
import { KanbanBoard } from "@/components/KanbanBoard";

vi.mock("@/lib/api", () => {
  class MockApiError extends Error {
    constructor(
      message: string,
      readonly status: number
    ) {
      super(message);
    }
  }

  return {
    ApiError: MockApiError,
    getCurrentUser: vi.fn(),
    login: vi.fn(),
    logout: vi.fn(),
    getBoard: vi.fn(),
    renameColumn: vi.fn(),
    createCard: vi.fn(),
    deleteCard: vi.fn(),
    moveCard: vi.fn(),
  };
});

const copyBoard = (): BoardData =>
  JSON.parse(JSON.stringify(initialData)) as BoardData;

describe("KanbanBoard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(getBoard).mockResolvedValue(copyBoard());
    vi.mocked(renameColumn).mockResolvedValue(copyBoard());
    vi.mocked(createCard).mockResolvedValue(copyBoard());
    vi.mocked(deleteCard).mockResolvedValue(copyBoard());
  });

  it("loads the board from the API", async () => {
    render(<KanbanBoard />);

    expect(await screen.findAllByTestId(/column-/i)).toHaveLength(5);
    expect(getBoard).toHaveBeenCalledOnce();
  });

  it("persists a column rename on blur", async () => {
    const user = userEvent.setup();
    const savedBoard = copyBoard();
    savedBoard.columns[0].title = "New Name";
    vi.mocked(renameColumn).mockResolvedValue(savedBoard);
    render(<KanbanBoard />);

    const column = await screen.findByTestId("column-col-backlog");
    const input = within(column).getByLabelText("Column title");
    await user.clear(input);
    await user.type(input, "New Name");
    await user.tab();

    await waitFor(() =>
      expect(renameColumn).toHaveBeenCalledWith("col-backlog", "New Name")
    );
    expect(input).toHaveValue("New Name");
  });

  it("adds and removes cards using the server board", async () => {
    const user = userEvent.setup();
    const savedBoard = copyBoard();
    savedBoard.cards["server-card"] = {
      id: "server-card",
      title: "New card",
      details: "Notes",
    };
    savedBoard.columns[0].cardIds.push("server-card");
    vi.mocked(createCard).mockResolvedValue(savedBoard);
    vi.mocked(deleteCard).mockResolvedValue(copyBoard());
    render(<KanbanBoard />);

    const column = await screen.findByTestId("column-col-backlog");
    await within(column)
      .findByRole("button", { name: /add a card/i })
      .then((button) => user.click(button));
    await user.type(within(column).getByPlaceholderText(/card title/i), "New card");
    await user.type(within(column).getByPlaceholderText(/details/i), "Notes");
    await user.click(within(column).getByRole("button", { name: /add card/i }));

    expect(await within(column).findByText("New card")).toBeInTheDocument();
    expect(createCard).toHaveBeenCalledWith(
      "col-backlog",
      "New card",
      "Notes"
    );

    await user.click(
      within(column).getByRole("button", { name: /delete new card/i })
    );
    await waitFor(() => expect(deleteCard).toHaveBeenCalledWith("server-card"));
  });

  it("shows save errors and keeps an unsaved card form open", async () => {
    const user = userEvent.setup();
    vi.mocked(createCard).mockRejectedValue(
      new ApiError("Database unavailable", 500)
    );
    render(<KanbanBoard />);

    const column = await screen.findByTestId("column-col-backlog");
    await user.click(
      await within(column).findByRole("button", { name: /add a card/i })
    );
    await user.type(within(column).getByPlaceholderText(/card title/i), "Retry me");
    await user.click(within(column).getByRole("button", { name: /add card/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Database unavailable"
    );
    expect(within(column).getByPlaceholderText(/card title/i)).toHaveValue(
      "Retry me"
    );
  });
});
