"use client";

import { useEffect, useState } from "react";
import {
  DndContext,
  DragOverlay,
  PointerSensor,
  useSensor,
  useSensors,
  closestCorners,
  type DragEndEvent,
  type DragStartEvent,
} from "@dnd-kit/core";
import { KanbanColumn } from "@/components/KanbanColumn";
import { KanbanCardPreview } from "@/components/KanbanCardPreview";
import { AiChatSidebar } from "@/components/AiChatSidebar";
import {
  ApiError,
  createCard,
  deleteCard,
  getBoard,
  moveCard as moveCardRequest,
  renameColumn,
  updateCard,
} from "@/lib/api";
import { moveCard, type BoardData } from "@/lib/kanban";

type KanbanBoardProps = {
  onSignOut?: () => Promise<void>;
};

export const KanbanBoard = ({ onSignOut }: KanbanBoardProps) => {
  const [board, setBoard] = useState<BoardData | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [chatCollapsed, setChatCollapsed] = useState(false);
  const [isChatPending, setIsChatPending] = useState(false);
  const [reloadCount, setReloadCount] = useState(0);
  const [error, setError] = useState("");
  const [activeCardId, setActiveCardId] = useState<string | null>(null);
  const isBoardBusy = isSaving || isChatPending;

  useEffect(() => {
    let isCurrent = true;
    setIsLoading(true);
    getBoard()
      .then((savedBoard) => {
        if (isCurrent) {
          setBoard(savedBoard);
          setError("");
        }
      })
      .catch((requestError: unknown) => {
        if (isCurrent) {
          setError(
            requestError instanceof ApiError
              ? requestError.message
              : "Unable to load your board. Please try again."
          );
        }
      })
      .finally(() => {
        if (isCurrent) {
          setIsLoading(false);
        }
      });
    return () => {
      isCurrent = false;
    };
  }, [reloadCount]);

  const sensors = useSensors(
    useSensor(PointerSensor, {
      activationConstraint: { distance: 6 },
    })
  );

  const updateBoard = async (
    save: () => Promise<BoardData>
  ): Promise<boolean> => {
    if (isBoardBusy) {
      return false;
    }
    setIsSaving(true);
    setError("");
    try {
      setBoard(await save());
      return true;
    } catch (requestError) {
      setError(
        requestError instanceof ApiError
          ? requestError.message
          : "Unable to save your change. Please try again."
      );
      return false;
    } finally {
      setIsSaving(false);
    }
  };

  const handleDragStart = (event: DragStartEvent) => {
    setActiveCardId(String(event.active.id));
  };

  const handleDragEnd = (event: DragEndEvent) => {
    const { active, over } = event;
    setActiveCardId(null);

    if (isBoardBusy || !board || !over || active.id === over.id) {
      return;
    }

    const cardId = String(active.id);
    const reorderedColumns = moveCard(
      board.columns,
      cardId,
      String(over.id)
    );
    if (reorderedColumns === board.columns) {
      return;
    }
    const destination = reorderedColumns.find((column) =>
      column.cardIds.includes(cardId)
    );
    if (!destination) {
      return;
    }
    const position = destination.cardIds.indexOf(cardId);
    void updateBoard(() =>
      moveCardRequest(cardId, destination.id, position)
    );
  };

  const handleRenameColumn = (columnId: string, title: string) =>
    updateBoard(() => renameColumn(columnId, title));

  const handleAddCard = (columnId: string, title: string, details: string) =>
    updateBoard(() =>
      createCard(columnId, title, details || "No details yet.")
    );

  const handleDeleteCard = (cardId: string) =>
    updateBoard(() => deleteCard(cardId));

  const handleEditCard = (cardId: string, title: string, details: string) =>
    updateBoard(() => updateCard(cardId, title, details));

  const handleSignOut = async () => {
    try {
      await onSignOut?.();
    } catch (requestError) {
      setError(
        requestError instanceof ApiError
          ? requestError.message
          : "Unable to sign out. Please try again."
      );
    }
  };

  if (!board) {
    return (
      <main className="flex min-h-screen flex-col items-center justify-center gap-4 px-6">
        {isLoading ? (
          <p role="status" className="text-sm text-[var(--gray-text)]">
            Loading your board...
          </p>
        ) : (
          <>
            <p role="alert" className="text-sm font-medium text-red-700">
              {error}
            </p>
            <button
              type="button"
              onClick={() => setReloadCount((count) => count + 1)}
              className="rounded-full border border-[var(--stroke)] px-4 py-2 text-sm font-semibold text-[var(--navy-dark)]"
            >
              Retry
            </button>
          </>
        )}
        {onSignOut && (
          <button
            type="button"
            onClick={handleSignOut}
            className="rounded-full border border-[var(--stroke)] px-4 py-2 text-sm font-semibold text-[var(--navy-dark)]"
          >
            Sign out
          </button>
        )}
      </main>
    );
  }

  const chatLabel = chatCollapsed ? "Expand board chat" : "Collapse board chat";
  const activeCard = activeCardId ? board.cards[activeCardId] : null;

  return (
    <div className="relative overflow-clip">
      <div className="pointer-events-none absolute left-0 top-0 h-[420px] w-[420px] -translate-x-1/3 -translate-y-1/3 rounded-full bg-[radial-gradient(circle,_rgba(32,157,215,0.25)_0%,_rgba(32,157,215,0.05)_55%,_transparent_70%)]" />
      <div className="pointer-events-none absolute bottom-0 right-0 h-[520px] w-[520px] translate-x-1/4 translate-y-1/4 rounded-full bg-[radial-gradient(circle,_rgba(117,57,145,0.18)_0%,_rgba(117,57,145,0.05)_55%,_transparent_75%)]" />

      <main className="relative mx-auto flex min-h-screen max-w-[1500px] flex-col gap-10 px-6 pb-16 pt-12">
        <header className="flex flex-col gap-6 rounded-[32px] border border-[var(--stroke)] bg-white/80 p-8 shadow-[var(--shadow)] backdrop-blur">
          <div className="flex flex-wrap items-start justify-between gap-6">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.35em] text-[var(--gray-text)]">
                Single Board Kanban
              </p>
              <h1 className="mt-3 font-display text-4xl font-semibold text-[var(--navy-dark)]">
                Kanban Studio
              </h1>
              <p className="mt-3 max-w-xl text-sm leading-6 text-[var(--gray-text)]">
                Keep momentum visible. Rename columns, drag cards between stages,
                and capture quick notes without getting buried in settings.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <div className="rounded-2xl border border-[var(--stroke)] bg-[var(--surface)] px-5 py-4">
                <p className="text-xs font-semibold uppercase tracking-[0.25em] text-[var(--gray-text)]">
                  Focus
                </p>
                <p className="mt-2 text-lg font-semibold text-[var(--primary-blue)]">
                  One board. Five columns. Zero clutter.
                </p>
              </div>
              {onSignOut && (
                <button
                  type="button"
                  onClick={handleSignOut}
                  disabled={isBoardBusy}
                  className="rounded-full border border-[var(--stroke)] px-4 py-2 text-sm font-semibold text-[var(--navy-dark)] transition hover:border-[var(--primary-blue)] hover:text-[var(--primary-blue)]"
                >
                  Sign out
                </button>
              )}
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-4">
            {board.columns.map((column) => (
              <div
                key={column.id}
                className="flex items-center gap-2 rounded-full border border-[var(--stroke)] px-4 py-2 text-xs font-semibold uppercase tracking-[0.2em] text-[var(--navy-dark)]"
              >
                <span className="h-2 w-2 rounded-full bg-[var(--accent-yellow)]" />
                {column.title}
              </div>
            ))}
          </div>
        </header>

        {error && (
          <p role="alert" className="text-sm font-medium text-red-700">
            {error}
          </p>
        )}
        {isSaving && (
          <p role="status" className="text-sm text-[var(--gray-text)]">
            Saving...
          </p>
        )}

        <DndContext
          sensors={sensors}
          collisionDetection={closestCorners}
          onDragStart={handleDragStart}
          onDragEnd={handleDragEnd}
        >
          <div className="flex flex-col items-start gap-6 2xl:flex-row">
            <section className="grid w-full min-w-0 gap-6 lg:grid-cols-5 2xl:flex-1">
              {board.columns.map((column) => (
                <KanbanColumn
                  key={column.id}
                  column={column}
                  cards={column.cardIds.map((cardId) => board.cards[cardId])}
                  onRename={handleRenameColumn}
                  onAddCard={handleAddCard}
                  onDeleteCard={handleDeleteCard}
                  onEditCard={handleEditCard}
                  isSaving={isBoardBusy}
                />
              ))}
            </section>
            <div
              className={`relative w-full shrink-0 2xl:sticky 2xl:top-6 motion-safe:transition-[width] motion-safe:duration-300 ${
                chatCollapsed ? "h-10 2xl:w-10" : "2xl:w-[340px]"
              }`}
            >
              <button
                type="button"
                aria-label={chatLabel}
                title={chatLabel}
                aria-expanded={!chatCollapsed}
                aria-controls="board-chat"
                onClick={() => setChatCollapsed((collapsed) => !collapsed)}
                className={`absolute z-10 grid size-10 place-items-center rounded-full border border-[var(--stroke)] text-[var(--navy-dark)] hover:text-[var(--primary-blue)] focus-visible:outline-2 focus-visible:outline-[var(--primary-blue)] ${
                  chatCollapsed
                    ? "right-0 top-0 bg-white shadow-md"
                    : "right-4 top-4 bg-[var(--surface)]"
                }`}
              >
                <svg
                  aria-hidden="true"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  className={`size-5 motion-safe:transition-transform ${chatCollapsed ? "rotate-180" : ""}`}
                >
                  <path d="m9 5 7 7-7 7" />
                </svg>
              </button>
              <div
                id="board-chat"
                inert={chatCollapsed}
                className={`w-full 2xl:w-[340px] motion-safe:transition-[opacity,translate,visibility] motion-safe:duration-300 ${
                  chatCollapsed ? "invisible absolute translate-x-full opacity-0" : ""
                }`}
              >
                <AiChatSidebar
                  onBoardUpdate={setBoard}
                  onPendingChange={setIsChatPending}
                  disabled={isSaving}
                />
              </div>
            </div>
          </div>
          <DragOverlay>
            {activeCard ? (
              <div className="w-[260px]">
                <KanbanCardPreview card={activeCard} />
              </div>
            ) : null}
          </DragOverlay>
        </DndContext>
      </main>
    </div>
  );
};
