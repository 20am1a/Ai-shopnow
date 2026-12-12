import { type FormEvent, useEffect, useRef, useState } from "react";

import { sendChatMessage } from "../api/client";
import type { ChatMessage } from "../types/chat";

const QUICK_PROMPTS = [
  "Hello",
  "What is AI_ShopNow?",
  "How can you help me shop across categories?",
  "Explain in Telugu",
];

function createMessageId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function formatTime(): string {
  return new Date().toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function ChatPanel() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [inputValue, setInputValue] = useState<string>("");
  const [isSending, setIsSending] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isSending]);

  async function submitPrompt(rawText: string) {
    const trimmed = rawText.trim();
    if (!trimmed) {
      setErrorMessage("Please enter a message before sending.");
      return;
    }

    if (isSending) {
      return;
    }

    setErrorMessage(null);
    const userMessage: ChatMessage = {
      id: createMessageId(),
      role: "user",
      text: trimmed,
      timestamp: formatTime(),
    };

    setMessages((prev) => [...prev, userMessage]);
    setInputValue("");
    setIsSending(true);

    try {
      const response = await sendChatMessage(trimmed);
      const assistantMessage: ChatMessage = {
        id: createMessageId(),
        role: "assistant",
        text: response.reply,
        timestamp: formatTime(),
      };
      setMessages((prev) => [...prev, assistantMessage]);
    } catch (error) {
      const message =
        error instanceof Error
          ? error.message
          : "Unable to reach AI_ShopNow right now. Please try again.";
      setErrorMessage(message);
    } finally {
      setIsSending(false);
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void submitPrompt(inputValue);
  }

  function handleClearChat() {
    setMessages([]);
    setErrorMessage(null);
  }

  return (
    <section className="panel chat-panel" aria-labelledby="chat-heading">
      <div className="panel__header">
        <div>
          <h2 id="chat-heading" className="panel__title">
            Ask AI_ShopNow (Gemini Chat)
          </h2>
          <p className="panel__hint">
            Text assistant for field operations · Supports English &amp; Telugu
          </p>
        </div>
        <button
          type="button"
          className="clear-chat-btn"
          onClick={handleClearChat}
          disabled={messages.length === 0 && !errorMessage}
        >
          Clear chat
        </button>
      </div>

      <div className="chat-prompts" aria-label="Suggested questions">
        {QUICK_PROMPTS.map((prompt) => (
          <button
            key={prompt}
            type="button"
            className="prompt-chip"
            onClick={() => void submitPrompt(prompt)}
            disabled={isSending}
          >
            {prompt}
          </button>
        ))}
      </div>

      <div className="chat-messages" role="log" aria-live="polite">
        {messages.length === 0 ? (
          <div className="chat-empty">
            <p className="chat-empty__title">Start a conversation</p>
            <p className="chat-empty__desc">
              Ask about field sales workflows, retailers, distributors, or tap a
              quick prompt above. (Live database queries come in a later step.)
            </p>
          </div>
        ) : (
          messages.map((msg) => (
            <div
              key={msg.id}
              className={`chat-row chat-row--${msg.role}`}
            >
              <div className={`chat-bubble chat-bubble--${msg.role}`}>
                <div className="chat-bubble__meta">
                  <span>{msg.role === "user" ? "You" : "AI_ShopNow"}</span>
                  <span>{msg.timestamp}</span>
                </div>
                <p className="chat-bubble__text">{msg.text}</p>
              </div>
            </div>
          ))
        )}

        {isSending && (
          <div className="chat-row chat-row--assistant">
            <div className="chat-bubble chat-bubble--assistant chat-bubble--loading">
              <div className="chat-bubble__meta">
                <span>AI_ShopNow</span>
              </div>
              <p className="chat-bubble__text">Thinking...</p>
            </div>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      {errorMessage && (
        <div className="chat-error" role="alert">
          <span>{errorMessage}</span>
          <button
            type="button"
            className="chat-error__dismiss"
            onClick={() => setErrorMessage(null)}
            aria-label="Dismiss chat error"
          >
            ×
          </button>
        </div>
      )}

      <form className="chat-form" onSubmit={handleSubmit}>
        <input
          type="text"
          className="chat-input"
          placeholder="Ask AI_ShopNow a question..."
          value={inputValue}
          onChange={(event) => {
            setInputValue(event.target.value);
            if (errorMessage) {
              setErrorMessage(null);
            }
          }}
          disabled={isSending}
          aria-label="Chat message"
        />
        <button
          type="submit"
          className="chat-send-btn"
          disabled={isSending}
        >
          {isSending ? "Sending..." : "Send"}
        </button>
      </form>
    </section>
  );
}
