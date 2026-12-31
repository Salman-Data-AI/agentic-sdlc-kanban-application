"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError, sendAiChat, type AIChatMessage } from "@/lib/api";
import type { BoardData } from "@/lib/kanban";

type AiChatSidebarProps = {
  onBoardUpdate: (board: BoardData) => void;
  onPendingChange: (isPending: boolean) => void;
  disabled?: boolean;
};

export const AiChatSidebar = ({
  onBoardUpdate,
  onPendingChange,
  disabled = false,
}: AiChatSidebarProps) => {
  const [messages, setMessages] = useState<AIChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [pendingMessage, setPendingMessage] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState("");
  const isSendingRef = useRef(false);
  const conversationRef = useRef<HTMLOListElement>(null);

  useEffect(() => {
    const conversation = conversationRef.current;
    if (conversation) {
      conversation.scrollTop = conversation.scrollHeight;
    }
  }, [messages, pendingMessage, isSending]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const message = input.trim();
    if (!message || disabled || isSendingRef.current) {
      return;
    }

    isSendingRef.current = true;
    setIsSending(true);
    setPendingMessage(message);
    setInput("");
    setError("");
    onPendingChange(true);

    try {
      const response = await sendAiChat(message, messages.slice(-20));
      setMessages((current) => [
        ...current,
        { role: "user", content: message },
        { role: "assistant", content: response.answer },
      ]);
      onBoardUpdate(response.board);
    } catch (requestError) {
      setInput(message);
      setError(
        requestError instanceof ApiError
          ? requestError.message
          : "Unable to send your message. Please try again."
      );
    } finally {
      isSendingRef.current = false;
      setIsSending(false);
      setPendingMessage("");
      onPendingChange(false);
    }
  };

  return (
    <aside
      aria-label="AI chat"
      aria-busy={isSending}
      className="flex h-[min(560px,75vh)] min-h-[380px] flex-col overflow-hidden rounded-[32px] border border-[var(--stroke)] bg-white/90 shadow-[var(--shadow)] backdrop-blur 2xl:h-[calc(100vh-3rem)] 2xl:max-h-[900px] 2xl:min-h-[480px]"
    >
      <header className="border-b border-[var(--stroke)] p-5">
        <p className="text-xs font-semibold uppercase tracking-[0.3em] text-[var(--primary-blue)]">
          AI assistant
        </p>
        <h2 className="mt-2 font-display text-xl font-semibold text-[var(--navy-dark)]">
          Board chat
        </h2>
        <p className="mt-2 text-sm leading-5 text-[var(--gray-text)]">
          Ask about your board or request card updates.
        </p>
      </header>

      <ol
        ref={conversationRef}
        aria-label="Conversation"
        aria-live="polite"
        className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-4"
      >
        {messages.length === 0 && !pendingMessage && (
          <li className="my-auto rounded-2xl border border-dashed border-[var(--stroke)] p-4 text-center text-sm leading-6 text-[var(--gray-text)]">
            Sending a message shares your board and chat with the AI provider.
            Use demo data only.
          </li>
        )}
        {messages.map((message, index) => (
          <li
            key={`${index}-${message.role}`}
            className={`max-w-[90%] rounded-2xl px-4 py-3 text-sm leading-5 ${
              message.role === "user"
                ? "ml-auto bg-[var(--navy-dark)] text-white"
                : "mr-auto border border-[var(--stroke)] bg-[var(--surface)] text-[var(--navy-dark)]"
            }`}
          >
            <p className="mb-1 text-[10px] font-semibold uppercase tracking-[0.2em] opacity-70">
              {message.role === "user" ? "You" : "Assistant"}
            </p>
            <p className="whitespace-pre-wrap break-words">{message.content}</p>
          </li>
        ))}
        {pendingMessage && (
          <li className="ml-auto max-w-[90%] rounded-2xl bg-[var(--navy-dark)] px-4 py-3 text-sm leading-5 text-white">
            <p className="mb-1 text-[10px] font-semibold uppercase tracking-[0.2em] opacity-70">
              You
            </p>
            <p className="whitespace-pre-wrap break-words">{pendingMessage}</p>
          </li>
        )}
        {isSending && (
          <li
            role="status"
            className="mr-auto rounded-2xl border border-[var(--stroke)] bg-[var(--surface)] px-4 py-3 text-sm text-[var(--gray-text)]"
          >
            Thinking...
          </li>
        )}
      </ol>

      <form
        onSubmit={handleSubmit}
        className="space-y-3 border-t border-[var(--stroke)] p-4"
      >
        <label
          htmlFor="ai-chat-message"
          className="text-xs font-semibold uppercase tracking-[0.2em] text-[var(--gray-text)]"
        >
          Message
        </label>
        <textarea
          id="ai-chat-message"
          aria-label="Message the AI assistant"
          value={input}
          onChange={(event) => {
            setInput(event.target.value);
            setError("");
          }}
          maxLength={2000}
          rows={3}
          disabled={disabled || isSending}
          placeholder="Ask a question or request a card change..."
          className="w-full resize-none rounded-2xl border border-[var(--stroke)] bg-white px-4 py-3 text-sm leading-5 text-[var(--navy-dark)] outline-none transition placeholder:text-[var(--gray-text)] focus:border-[var(--primary-blue)] disabled:bg-[var(--surface)]"
        />
        {error && (
          <p role="alert" className="text-sm font-medium text-red-700">
            {error}
          </p>
        )}
        <button
          type="submit"
          disabled={disabled || isSending || !input.trim()}
          className="w-full rounded-full bg-[var(--secondary-purple)] px-5 py-3 text-sm font-semibold text-white transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {isSending ? "Sending..." : "Send message"}
        </button>
      </form>
    </aside>
  );
};
