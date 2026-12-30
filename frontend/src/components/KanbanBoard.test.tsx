import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  createCard,
  deleteCard,
  getBoard,
  renameColumn,
  sendAiChat,
  updateCard,
  type AIChatResponse,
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
    updateCard: vi.fn(),
    moveCard: vi.fn(),
    sendAiChat: vi.fn(),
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
    vi.mocked(updateCard).mockResolvedValue(copyBoard());
    vi.mocked(sendAiChat).mockResolvedValue({
      answer: "No board changes needed.",
      board: copyBoard(),
    });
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

  it("edits a card and displays the server-confirmed values", async () => {
    const user = userEvent.setup();
    const savedBoard = copyBoard();
    savedBoard.cards["card-1"] = {
      ...savedBoard.cards["card-1"],
      title: "Updated card",
      details: "Updated notes",
    };
    vi.mocked(updateCard).mockResolvedValue(savedBoard);
    render(<KanbanBoard />);

    const card = await screen.findByTestId("card-card-1");
    await user.click(
      within(card).getByRole("button", { name: "Edit Align roadmap themes" })
    );
    await user.clear(within(card).getByLabelText("Card title"));
    await user.type(within(card).getByLabelText("Card title"), "Updated card");
    await user.clear(within(card).getByLabelText("Card details"));
    await user.type(within(card).getByLabelText("Card details"), "Updated notes");
    await user.click(within(card).getByRole("button", { name: "Save changes" }));

    await waitFor(() =>
      expect(updateCard).toHaveBeenCalledWith(
        "card-1",
        "Updated card",
        "Updated notes"
      )
    );
    expect(
      within(card).getByRole("heading", { name: "Updated card" })
    ).toBeInTheDocument();
    expect(within(card).getByText("Updated notes")).toBeInTheDocument();
  });

  it("keeps card edits available after a failed save", async () => {
    const user = userEvent.setup();
    vi.mocked(updateCard).mockRejectedValue(
      new ApiError("Unable to update card", 500)
    );
    render(<KanbanBoard />);

    const card = await screen.findByTestId("card-card-1");
    await user.click(
      within(card).getByRole("button", { name: "Edit Align roadmap themes" })
    );
    await user.clear(within(card).getByLabelText("Card title"));
    await user.type(within(card).getByLabelText("Card title"), "Retry this edit");
    await user.click(within(card).getByRole("button", { name: "Save changes" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Unable to update card"
    );
    expect(within(card).getByLabelText("Card title")).toHaveValue(
      "Retry this edit"
    );
  });

  it("sends chat history and displays the returned answer and board", async () => {
    const user = userEvent.setup();
    const updatedBoard = copyBoard();
    updatedBoard.cards["card-1"] = {
      ...updatedBoard.cards["card-1"],
      title: "Updated by AI",
    };
    vi.mocked(sendAiChat)
      .mockResolvedValueOnce({
        answer: "There are two cards in Backlog.",
        board: copyBoard(),
      })
      .mockResolvedValueOnce({
        answer: "I updated the roadmap card.",
        board: updatedBoard,
      });
    render(<KanbanBoard />);

    const input = await screen.findByRole("textbox", {
      name: "Message the AI assistant",
    });
    await user.type(input, "How many backlog cards are there?");
    await user.click(screen.getByRole("button", { name: "Send message" }));
    expect(
      await screen.findByText("There are two cards in Backlog.")
    ).toBeInTheDocument();

    await user.type(input, "Update the roadmap card.");
    await user.click(screen.getByRole("button", { name: "Send message" }));
    expect(
      await screen.findByText("I updated the roadmap card.")
    ).toBeInTheDocument();
    await waitFor(() =>
      expect(sendAiChat).toHaveBeenNthCalledWith(2, "Update the roadmap card.", [
        { role: "user", content: "How many backlog cards are there?" },
        { role: "assistant", content: "There are two cards in Backlog." },
      ])
    );
    expect(
      await screen.findByRole("heading", { name: "Updated by AI" })
    ).toBeInTheDocument();
  });

  it("disables duplicate chat sends and board controls while waiting", async () => {
    const user = userEvent.setup();
    let resolveResponse: (response: AIChatResponse) => void = () => {};
    vi.mocked(sendAiChat).mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveResponse = resolve;
        })
    );
    render(<KanbanBoard />);

    const input = await screen.findByRole("textbox", {
      name: "Message the AI assistant",
    });
    await user.type(input, "Move the roadmap card.");
    const sendButton = screen.getByRole("button", { name: "Send message" });
    await user.click(sendButton);

    expect(screen.getByText("Thinking...")).toBeInTheDocument();
    expect(input).toBeDisabled();
    expect(sendButton).toBeDisabled();
    expect(
      screen.getByRole("button", { name: "Edit Align roadmap themes" })
    ).toBeDisabled();
    expect(sendAiChat).toHaveBeenCalledOnce();

    resolveResponse({ answer: "Done.", board: copyBoard() });
    expect(await screen.findByText("Done.")).toBeInTheDocument();
  });

  it("shows chat errors and retains the unsent message", async () => {
    const user = userEvent.setup();
    vi.mocked(sendAiChat).mockRejectedValue(
      new ApiError("OpenRouter is unavailable", 502)
    );
    render(<KanbanBoard />);

    const input = await screen.findByRole("textbox", {
      name: "Message the AI assistant",
    });
    await user.type(input, "Summarize the board.");
    await user.click(screen.getByRole("button", { name: "Send message" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "OpenRouter is unavailable"
    );
    expect(input).toHaveValue("Summarize the board.");
  });
});
