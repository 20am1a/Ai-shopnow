import { type FormEvent, useEffect, useRef, useState } from "react";
import {
  BarChart3,
  Bot,
  Copy,
  Send,
  Sparkles,
  Trash2,
  User,
} from "lucide-react";

import { sendChatMessage } from "../api/client";
import type { ChatMessage } from "../types/chat";
import type { ConfirmDialogState } from "../types/navigation";
import type { OverviewAnalyticsResponse } from "../types/operations";
import { BarChartSvg } from "../components/charts/Charts";

const SUGGESTED_QUESTIONS = [
  "What is VoiceOps AI and how does it help field sales reps?",
  "Give me best practices to improve retailer QR scan adoption.",
  "Compare field visit priorities for distributors vs retailers.",
  "Explain VoiceOps AI in Telugu.",
];

function createId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function nowTime(): string {
  return new Date().toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });
}

function renderInlineBold(text: string) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return <code key={idx}>{part.slice(1, -1)}</code>;
    }
    return <span key={idx}>{part}</span>;
  });
}

function FormattedAiReply({ text }: { text: string }) {
  const lines = text.split("\n");
  const blocks: Array<
    | { type: "p"; text: string }
    | { type: "ul"; items: string[] }
    | { type: "table"; headers: string[]; rows: string[][] }
  > = [];

  let i = 0;
  while (i < lines.length) {
    const raw = lines[i].trim();
    if (!raw) {
      i += 1;
      continue;
    }

    // Markdown table block
    if (
      raw.startsWith("|") &&
      i + 1 < lines.length &&
      /^\|[\s:-]+\|/.test(lines[i + 1].trim())
    ) {
      const headers = raw
        .split("|")
        .slice(1, -1)
        .map((c) => c.trim());
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        rows.push(
          lines[i]
            .trim()
            .split("|")
            .slice(1, -1)
            .map((c) => c.trim()),
        );
        i += 1;
      }
      blocks.push({ type: "table", headers, rows });
      continue;
    }

    // Bullet list block
    if (/^[-*•]\s+/.test(raw)) {
      const items: string[] = [];
      while (i < lines.length && /^[-*•]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^[-*•]\s+/, ""));
        i += 1;
      }
      blocks.push({ type: "ul", items });
      continue;
    }

    blocks.push({ type: "p", text: raw });
    i += 1;
  }

  return (
    <div className="formatted-reply">
      {blocks.map((block, idx) => {
        if (block.type === "ul") {
          return (
            <ul key={idx} className="formatted-reply__list">
              {block.items.map((item, j) => (
                <li key={j}>{renderInlineBold(item)}</li>
              ))}
            </ul>
          );
        }
        if (block.type === "table") {
          return (
            <div key={idx} className="table-scroll">
              <table className="saas-table saas-table--compact">
                <thead>
                  <tr>
                    {block.headers.map((h, j) => (
                      <th key={j}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {block.rows.map((row, rIdx) => (
                    <tr key={rIdx}>
                      {row.map((cell, cIdx) => (
                        <td key={cIdx}>{renderInlineBold(cell)}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        }
        return (
          <p key={idx} className="formatted-reply__p">
            {renderInlineBold(block.text)}
          </p>
        );
      })}
    </div>
  );
}

interface AiChatPageProps {
  analytics: OverviewAnalyticsResponse | null;
  onNotify: (title: string, tone?: "success" | "info" | "error") => void;
  onRequestConfirm: (dialog: ConfirmDialogState) => void;
}

export function AiChatPage({
  analytics,
  onNotify,
  onRequestConfirm,
}: AiChatPageProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [inputValue, setInputValue] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [showDataSnapshot, setShowDataSnapshot] = useState(false);

  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isSending]);

  async function submitQuestion(raw: string) {
    const trimmed = raw.trim();
    if (!trimmed) {
      setErrorMessage("Please enter a question before sending.");
      return;
    }
    if (isSending) {
      return;
    }

    setErrorMessage(null);
    setMessages((prev) => [
      ...prev,
      { id: createId(), role: "user", text: trimmed, timestamp: nowTime() },
    ]);
    setInputValue("");
    setIsSending(true);

    try {
      const response = await sendChatMessage(trimmed);
      setMessages((prev) => [
        ...prev,
        {
          id: createId(),
          role: "assistant",
          text: response.reply,
          timestamp: nowTime(),
        },
      ]);
    } catch (error) {
      const msg =
        error instanceof Error
          ? error.message
          : "Unable to reach Gemini Chat right now.";
      setErrorMessage(msg);
    } finally {
      setIsSending(false);
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void submitQuestion(inputValue);
  }

  function handleClear() {
    onRequestConfirm({
      title: "Clear chat conversation?",
      message: "All messages in this AI Chat session will be removed.",
      confirmLabel: "Clear Chat",
      onConfirm: () => {
        setMessages([]);
        setErrorMessage(null);
        onNotify("Chat conversation cleared", "info");
      },
    });
  }

  async function handleCopy(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      onNotify("AI response copied", "success");
    } catch {
      onNotify("Could not copy text", "error");
    }
  }

  return (
    <div className="page-stack">
      <div className="chat-layout">
        <section className="glass-card panel-card chat-main-card">
          <div className="panel-card__header">
            <div className="title-with-icon">
              <Sparkles size={18} className="text-cyan" />
              <div>
                <h2 className="panel-card__title">AI_ShopNow Text Chat</h2>
                <p className="panel-card__sub">
                  Powered by backend Gemini API · Supports English &amp; Telugu
                </p>
              </div>
            </div>

            <div className="btn-row">
              <button
                type="button"
                className="btn-secondary"
                onClick={() => setShowDataSnapshot((prev) => !prev)}
              >
                <BarChart3 size={15} />
                {showDataSnapshot ? "Hide Live Chart" : "Live Data Chart"}
              </button>
              <button
                type="button"
                className="btn-secondary"
                onClick={handleClear}
                disabled={messages.length === 0 && !errorMessage}
              >
                <Trash2 size={15} />
                Clear
              </button>
            </div>
          </div>

          {showDataSnapshot && analytics && (
            <div className="glass-inset chart-drawer">
              <div className="chart-drawer__grid">
                <div>
                  <h4 className="mini-heading">State Scan Snapshot (SQLite)</h4>
                  <BarChartSvg
                    data={analytics.state_performance.map((s) => ({
                      label: s.state,
                      primaryValue: s.scanned_retailers,
                      secondaryValue: s.unscanned_retailers,
                    }))}
                  />
                </div>
                <div className="table-scroll">
                  <h4 className="mini-heading">Top Priority Districts</h4>
                  <table className="saas-table saas-table--compact">
                    <thead>
                      <tr>
                        <th>District</th>
                        <th>State</th>
                        <th>Unscanned</th>
                        <th>Scan Rate</th>
                      </tr>
                    </thead>
                    <tbody>
                      {analytics.district_performance.slice(0, 5).map((d) => (
                        <tr key={d.district}>
                          <td>{d.district}</td>
                          <td>{d.state}</td>
                          <td>{d.unscanned_retailers}</td>
                          <td>{d.scan_rate_percent}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          <div className="suggested-chips">
            {SUGGESTED_QUESTIONS.map((q) => (
              <button
                key={q}
                type="button"
                className="chip-btn"
                onClick={() => void submitQuestion(q)}
                disabled={isSending}
              >
                {q}
              </button>
            ))}
          </div>

          <div className="saas-chat-scroll" role="log" aria-live="polite">
            {messages.length === 0 ? (
              <div className="chat-zero">
                <Bot size={30} className="text-cyan" />
                <h3>Ask AI_ShopNow anything about products &amp; orders</h3>
                <p>
                  Select a suggested question above or type your own in English or
                  Telugu. (For live SQLite queries by voice, use the AI Voice
                  Assistant page.)
                </p>
              </div>
            ) : (
              messages.map((msg) => (
                <div
                  key={msg.id}
                  className={`saas-msg saas-msg--${msg.role}`}
                >
                  <div className="saas-msg__avatar">
                    {msg.role === "user" ? <User size={15} /> : <Bot size={15} />}
                  </div>
                  <div className="saas-msg__bubble">
                    <div className="saas-msg__meta">
                      <span>{msg.role === "user" ? "You" : "AI_ShopNow"}</span>
                      <div className="saas-msg__actions">
                        <span>{msg.timestamp}</span>
                        {msg.role === "assistant" && (
                          <button
                            type="button"
                            className="icon-btn"
                            onClick={() => void handleCopy(msg.text)}
                            title="Copy response"
                            aria-label="Copy response"
                          >
                            <Copy size={13} />
                          </button>
                        )}
                      </div>
                    </div>
                    {msg.role === "assistant" ? (
                      <FormattedAiReply text={msg.text} />
                    ) : (
                      <p className="formatted-reply__p">{msg.text}</p>
                    )}
                  </div>
                </div>
              ))
            )}

            {isSending && (
              <div className="saas-msg saas-msg--assistant">
                <div className="saas-msg__avatar">
                  <Bot size={15} />
                </div>
                <div className="saas-msg__bubble">
                  <div className="typing-dots" aria-label="AI_ShopNow is thinking">
                    <span />
                    <span />
                    <span />
                  </div>
                </div>
              </div>
            )}
            <div ref={endRef} />
          </div>

          {errorMessage && (
            <div className="glass-card error-card" role="alert">
              <span>{errorMessage}</span>
              <button
                type="button"
                className="btn-secondary"
                onClick={() => setErrorMessage(null)}
              >
                Dismiss
              </button>
            </div>
          )}

          <form className="saas-chat-form" onSubmit={handleSubmit}>
            <input
              type="text"
              value={inputValue}
              onChange={(e) => {
                setInputValue(e.target.value);
                if (errorMessage) {
                  setErrorMessage(null);
                }
              }}
              placeholder="Ask a question in English or Telugu..."
              disabled={isSending}
              aria-label="AI Chat question input"
            />
            <button type="submit" className="btn-primary" disabled={isSending}>
              <Send size={15} />
              {isSending ? "Sending..." : "Send"}
            </button>
          </form>
        </section>
      </div>
    </div>
  );
}
