import type { BoardData } from "@/lib/kanban";

export type CurrentUser = {
  userId: string;
  username: string;
};

export type AIChatMessage = {
  role: "user" | "assistant";
  content: string;
};

export type AIChatResponse = {
  answer: string;
  board: BoardData;
};

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const request = async <T>(
  path: string,
  options: RequestInit = {}
): Promise<T> => {
  const response = await fetch(path, {
    ...options,
    credentials: "same-origin",
    headers: {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...options.headers,
    },
  });

  if (!response.ok) {
    const body = await response.text();
    let message = body || response.statusText;
    try {
      const errorBody = JSON.parse(body) as { detail?: string };
      message = errorBody.detail ?? message;
    } catch {
      // Keep the response text when the server did not return JSON.
    }
    throw new ApiError(message, response.status);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
};

export const getCurrentUser = () => request<CurrentUser>("/api/auth/me");

export const login = (username: string, password: string) =>
  request<CurrentUser>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });

export const logout = () =>
  request<void>("/api/auth/logout", { method: "POST" });

export const getBoard = () => request<BoardData>("/api/board");

export const renameColumn = (columnId: string, title: string) =>
  request<BoardData>(`/api/board/columns/${encodeURIComponent(columnId)}`, {
    method: "PATCH",
    body: JSON.stringify({ title }),
  });

export const createCard = (
  columnId: string,
  title: string,
  details: string
) =>
  request<BoardData>(
    `/api/board/columns/${encodeURIComponent(columnId)}/cards`,
    {
      method: "POST",
      body: JSON.stringify({ title, details }),
    }
  );

export const deleteCard = (cardId: string) =>
  request<BoardData>(`/api/board/cards/${encodeURIComponent(cardId)}`, {
    method: "DELETE",
  });

export const updateCard = (cardId: string, title: string, details: string) =>
  request<BoardData>(`/api/board/cards/${encodeURIComponent(cardId)}`, {
    method: "PUT",
    body: JSON.stringify({ title, details }),
  });

export const moveCard = (
  cardId: string,
  columnId: string,
  position: number
) =>
  request<BoardData>(
    `/api/board/cards/${encodeURIComponent(cardId)}/position`,
    {
      method: "PATCH",
      body: JSON.stringify({ columnId, position }),
    }
  );

export const sendAiChat = (message: string, history: AIChatMessage[]) =>
  request<AIChatResponse>("/api/ai/chat", {
    method: "POST",
    body: JSON.stringify({ message, history }),
  });
