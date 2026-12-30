import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, getBoard, getCurrentUser, login, logout } from "@/lib/api";
import { initialData, type BoardData } from "@/lib/kanban";
import { KanbanApp } from "@/components/KanbanApp";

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

describe("KanbanApp", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(getCurrentUser).mockRejectedValue(
      new ApiError("Authentication required", 401)
    );
    vi.mocked(login).mockImplementation(async (username, password) => {
      if (username !== "user" || password !== "password") {
        throw new ApiError("Invalid username or password", 401);
      }
      return { userId: "user", username: "user" };
    });
    vi.mocked(logout).mockResolvedValue(undefined);
    vi.mocked(getBoard).mockResolvedValue(copyBoard());
  });

  it("authenticates through the backend and shows server errors for invalid credentials", async () => {
    const user = userEvent.setup();
    render(<KanbanApp />);

    await user.type(await screen.findByLabelText("Username"), "wrong");
    await user.type(screen.getByLabelText("Password"), "credentials");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Invalid username or password."
    );
    expect(login).toHaveBeenCalledWith("wrong", "credentials");
    expect(screen.queryByTestId("column-col-backlog")).not.toBeInTheDocument();
  });

  it("loads the server board and clears the backend session on sign-out", async () => {
    const user = userEvent.setup();
    render(<KanbanApp />);

    await user.type(await screen.findByLabelText("Username"), "user");
    await user.type(screen.getByLabelText("Password"), "password");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findAllByTestId(/column-/i)).toHaveLength(5);
    expect(login).toHaveBeenCalledWith("user", "password");

    await user.click(screen.getByRole("button", { name: "Sign out" }));

    expect(logout).toHaveBeenCalledOnce();
    expect(await screen.findByRole("button", { name: "Sign in" })).toBeInTheDocument();
    expect(screen.queryByTestId("column-col-backlog")).not.toBeInTheDocument();
  });
});
