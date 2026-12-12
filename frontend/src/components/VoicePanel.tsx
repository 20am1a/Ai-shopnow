import { useCallback, useEffect, useRef, useState } from "react";

import { getVoiceWebSocketUrl } from "../api/client";
import {
  getFriendlyMicError,
  type MicrophoneController,
  PcmAudioPlayer,
  startMicrophoneCapture,
} from "../audio/voiceAudio";
import type {
  VoiceConnectionStatus,
  VoiceServerEvent,
  VoiceToolActivityItem,
  VoiceToolStatus,
  VoiceTranscriptItem,
} from "../types/voice";

const TOOL_LABELS: Record<string, string> = {
  get_retailer_details: "Retailer Lookup",
  get_distributor_details: "Distributor Lookup",
  get_pending_orders: "Pending Orders",
  get_unscanned_retailers: "Unscanned QR Count",
  get_district_performance: "District Performance",
  get_product_stock: "Product Stock",
};

const TOOL_STATUS_LABELS: Record<VoiceToolStatus, string> = {
  running: "Checking DB...",
  completed: "Retrieved",
  not_found: "No Match",
  error: "Blocked / Error",
  cancelled: "Cancelled",
};

const WAVEFORM_MULTIPLIERS = [
  0.35, 0.55, 0.78, 0.95, 0.7, 0.88, 1.0, 0.82, 0.65, 0.92, 0.75, 0.5, 0.85,
  0.62, 0.45, 0.3,
];

function createTranscriptId(): string {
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

interface InternalTranscriptItem extends VoiceTranscriptItem {
  isInterim?: boolean;
}

function upsertTranscriptChunk(
  items: InternalTranscriptItem[],
  role: "user" | "assistant",
  chunkText: string,
  finished: boolean,
  interim = false,
): InternalTranscriptItem[] {
  if (!chunkText) {
    return items;
  }

  const last = items[items.length - 1];
  if (last && last.role === role && !last.finished && !last.interrupted) {
    let nextText = last.text;
    if (interim || last.isInterim) {
      nextText = chunkText;
    } else if (chunkText.startsWith(last.text)) {
      nextText = chunkText;
    } else if (!last.text.startsWith(chunkText)) {
      nextText = `${last.text}${chunkText}`;
    }

    const updated: InternalTranscriptItem = {
      ...last,
      text: nextText,
      finished,
      isInterim: interim,
    };
    return [...items.slice(0, -1), updated];
  }

  return [
    ...items,
    {
      id: createTranscriptId(),
      role,
      text: chunkText,
      timestamp: nowTime(),
      finished,
      isInterim: interim,
    },
  ];
}

function markLastTurnState(
  items: InternalTranscriptItem[],
  options: { role?: "user" | "assistant"; interrupted?: boolean },
): InternalTranscriptItem[] {
  const next = [...items];
  for (let i = next.length - 1; i >= 0; i -= 1) {
    const item = next[i];
    if (options.role && item.role !== options.role) {
      continue;
    }
    if (!item.finished) {
      next[i] = {
        ...item,
        finished: true,
        isInterim: false,
        interrupted: options.interrupted ?? item.interrupted,
      };
      if (options.role) {
        break;
      }
    }
  }
  return next;
}

export function VoicePanel() {
  const [status, setStatus] = useState<VoiceConnectionStatus>("disconnected");
  const [activeModel, setActiveModel] = useState<string>("gemini-3.8-live");
  const [isMuted, setIsMuted] = useState<boolean>(false);
  const [isSpeaking, setIsSpeaking] = useState<boolean>(false);
  const [audioLevel, setAudioLevel] = useState<number>(0);
  const [micPermission, setMicPermission] = useState<
    "unknown" | "granted" | "denied"
  >("unknown");
  const [transcript, setTranscript] = useState<InternalTranscriptItem[]>([]);
  const [toolActivities, setToolActivities] = useState<VoiceToolActivityItem[]>([]);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const micRef = useRef<MicrophoneController | null>(null);
  const playerRef = useRef<PcmAudioPlayer | null>(null);
  const manualStopRef = useRef<boolean>(false);
  const reconnectAttemptsRef = useRef<number>(0);
  const reconnectTimerRef = useRef<number | null>(null);
  const transcriptEndRef = useRef<HTMLDivElement | null>(null);
  const micLevelRef = useRef<number>(0);
  const speakerLevelRef = useRef<number>(0);

  useEffect(() => {
    transcriptEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [transcript]);

  const cleanupResources = useCallback(async (sendStopSignal: boolean) => {
    if (reconnectTimerRef.current !== null) {
      window.clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }

    const ws = wsRef.current;
    wsRef.current = null;
    if (ws) {
      ws.onopen = null;
      ws.onmessage = null;
      ws.onerror = null;
      ws.onclose = null;
      if (sendStopSignal && ws.readyState === WebSocket.OPEN) {
        try {
          ws.send(JSON.stringify({ type: "stop" }));
        } catch {
          // Ignore send failure during shutdown.
        }
      }
      if (
        ws.readyState === WebSocket.OPEN ||
        ws.readyState === WebSocket.CONNECTING
      ) {
        ws.close(1000, "Client stopped voice session");
      }
    }

    const mic = micRef.current;
    micRef.current = null;
    if (mic) {
      await mic.stop();
    }

    const player = playerRef.current;
    playerRef.current = null;
    if (player) {
      await player.close();
    }

    micLevelRef.current = 0;
    speakerLevelRef.current = 0;
    setAudioLevel(0);
    setIsSpeaking(false);
    setIsMuted(false);
  }, []);

  useEffect(() => {
    return () => {
      manualStopRef.current = true;
      void cleanupResources(false);
    };
  }, [cleanupResources]);

  const startVoiceSession = useCallback(
    async (isReconnect = false) => {
      if (!isReconnect) {
        manualStopRef.current = false;
        reconnectAttemptsRef.current = 0;
        setErrorMessage(null);
      }

      await cleanupResources(false);
      setStatus(isReconnect ? "reconnecting" : "connecting");

      const player = new PcmAudioPlayer(
        (speaking) => {
          setIsSpeaking(speaking);
          if (!speaking) {
            speakerLevelRef.current = 0;
            setAudioLevel(micLevelRef.current);
          }
        },
        (level) => {
          speakerLevelRef.current = level;
          setAudioLevel(Math.max(level, micLevelRef.current));
        },
      );
      playerRef.current = player;

      try {
        await player.prepare();
      } catch {
        // Browser will still resume audio context on first buffer if needed.
      }

      let mic: MicrophoneController;
      try {
        mic = await startMicrophoneCapture(
          (pcmBuffer) => {
            const socket = wsRef.current;
            if (socket && socket.readyState === WebSocket.OPEN) {
              socket.send(pcmBuffer);
            }
          },
          (level) => {
            micLevelRef.current = level;
            setAudioLevel(Math.max(level, speakerLevelRef.current));
          },
        );
        micRef.current = mic;
        setMicPermission("granted");
      } catch (error) {
        const friendly = getFriendlyMicError(error);
        if (
          error instanceof DOMException &&
          (error.name === "NotAllowedError" || error.name === "PermissionDeniedError")
        ) {
          setMicPermission("denied");
        }
        setErrorMessage(friendly);
        setStatus("error");
        await cleanupResources(false);
        return;
      }

      const wsUrl = getVoiceWebSocketUrl();
      const ws = new WebSocket(wsUrl);
      ws.binaryType = "arraybuffer";
      wsRef.current = ws;

      let receivedFatalError = false;

      ws.onmessage = (event) => {
        if (event.data instanceof ArrayBuffer) {
          player.enqueuePcmChunk(event.data);
          return;
        }

        if (typeof event.data !== "string") {
          return;
        }

        let payload: VoiceServerEvent;
        try {
          payload = JSON.parse(event.data) as VoiceServerEvent;
        } catch {
          return;
        }

        if (payload.type === "status") {
          if (payload.model) {
            setActiveModel(payload.model);
          }
          if (payload.status === "connected") {
            reconnectAttemptsRef.current = 0;
            setStatus("connected");
          } else if (payload.status === "connecting") {
            setStatus(isReconnect ? "reconnecting" : "connecting");
          } else if (payload.status === "closed" && !receivedFatalError) {
            setStatus("disconnected");
          }
          return;
        }

        if (payload.type === "input_transcript") {
          setTranscript((prev) =>
            upsertTranscriptChunk(
              prev,
              "user",
              payload.text,
              Boolean(payload.finished),
              Boolean(payload.interim),
            ),
          );
          return;
        }

        if (payload.type === "output_transcript") {
          setTranscript((prev) =>
            upsertTranscriptChunk(
              prev,
              "assistant",
              payload.text,
              Boolean(payload.finished),
              false,
            ),
          );
          return;
        }

        if (payload.type === "interrupted") {
          player.interrupt();
          setTranscript((prev) =>
            markLastTurnState(prev, { role: "assistant", interrupted: true }),
          );
          return;
        }

        if (payload.type === "turn_complete") {
          player.markTurnComplete();
          setTranscript((prev) => markLastTurnState(prev, {}));
          return;
        }

        if (payload.type === "tool_status") {
          const callId = payload.call_id || createTranscriptId();
          const summaryText =
            payload.summary ||
            `Running ${TOOL_LABELS[payload.tool_name] ?? payload.tool_name}...`;

          setToolActivities((prev) => {
            const existingIndex = prev.findIndex(
              (item) =>
                item.callId === callId &&
                (payload.status !== "running" || item.toolName === payload.tool_name),
            );
            const nextItem: VoiceToolActivityItem = {
              id: existingIndex >= 0 ? prev[existingIndex].id : createTranscriptId(),
              callId,
              toolName:
                payload.tool_name === "cancelled" && existingIndex >= 0
                  ? prev[existingIndex].toolName
                  : payload.tool_name,
              status: payload.status,
              found: payload.found,
              summary: summaryText,
              insight: payload.insight,
              metrics: payload.metrics,
              timestamp: nowTime(),
            };
            if (existingIndex >= 0) {
              const updated = [...prev];
              updated[existingIndex] = nextItem;
              return updated;
            }
            return [...prev.slice(-5), nextItem];
          });
          return;
        }

        if (payload.type === "error") {
          setErrorMessage(payload.message);
          if (!payload.recoverable) {
            receivedFatalError = true;
            manualStopRef.current = true;
          }
          setStatus("error");
        }
      };

      ws.onerror = () => {
        if (!manualStopRef.current && !receivedFatalError) {
          setErrorMessage(
            "Unable to reach the voice server. Confirm the FastAPI backend is running on port 8000.",
          );
          setStatus("error");
        }
      };

      ws.onclose = () => {
        if (manualStopRef.current || receivedFatalError) {
          void cleanupResources(false);
          if (!receivedFatalError) {
            setStatus("disconnected");
          }
          return;
        }

        if (reconnectAttemptsRef.current < 1) {
          reconnectAttemptsRef.current += 1;
          setStatus("reconnecting");
          setErrorMessage("Voice connection interrupted. Attempting to reconnect...");
          reconnectTimerRef.current = window.setTimeout(() => {
            void startVoiceSession(true);
          }, 1200);
        } else {
          void cleanupResources(false);
          setStatus("error");
          setErrorMessage(
            "Voice connection closed. Tap Start Conversation to reconnect.",
          );
        }
      };
    },
    [cleanupResources],
  );

  async function handleStopConversation() {
    manualStopRef.current = true;
    await cleanupResources(true);
    setStatus("disconnected");
  }

  function handleToggleMute() {
    const nextMuted = !isMuted;
    setIsMuted(nextMuted);
    micRef.current?.setMuted(nextMuted);

    if (nextMuted && wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "audio_stream_end" }));
    }
  }

  const isSessionActive =
    status === "connected" ||
    status === "connecting" ||
    status === "reconnecting";

  const statusText: Record<VoiceConnectionStatus, string> = {
    disconnected: "Disconnected",
    connecting: "Connecting...",
    connected: `Connected (${activeModel})`,
    reconnecting: "Reconnecting...",
    error: "Connection Issue",
  };

  const runningTool = toolActivities.find((item) => item.status === "running");
  const latestTool = toolActivities[toolActivities.length - 1];
  const latestUserQuestion = [...transcript]
    .reverse()
    .find((item) => item.role === "user");
  const latestAssistantReply = [...transcript]
    .reverse()
    .find((item) => item.role === "assistant");

  const activityLabel =
    status !== "connected"
      ? status === "connecting" || status === "reconnecting"
        ? "Preparing Gemini Live session..."
        : "Tap Start Conversation to speak hands-free"
      : runningTool
        ? `Looking up database (${runningTool.toolName})...`
        : isSpeaking
          ? "AI_ShopNow is speaking (speak anytime to interrupt)"
          : isMuted
            ? "Microphone muted"
            : "Listening — ask about retailers, districts, stock, or speak in Telugu";

  return (
    <section className="panel voice-panel" aria-labelledby="voice-heading">
      <div className="panel__header">
        <div>
          <h2 id="voice-heading" className="panel__title">
            Real-Time Voice Assistant (Gemini Live)
          </h2>
          <p className="panel__hint">
            Hands-free voice conversation · English &amp; Telugu · Supports barge-in
          </p>
        </div>

        <span className={`voice-status voice-status--${status}`}>
          <span className="status-dot" aria-hidden="true" />
          {statusText[status]}
        </span>
      </div>

      <div className="voice-stage">
        <div className="voice-indicators">
          <span
            className={`activity-badge${
              status === "connected" && !isMuted && !isSpeaking
                ? " activity-badge--listening"
                : isSpeaking
                  ? " activity-badge--speaking"
                  : isMuted && status === "connected"
                    ? " activity-badge--muted"
                    : ""
            }`}
          >
            {activityLabel}
          </span>
          {micPermission === "denied" && (
            <span className="mic-perm-note">Mic permission blocked</span>
          )}
        </div>

        <div
          className={`waveform${
            isSpeaking
              ? " waveform--speaking"
              : status === "connected" && !isMuted
                ? " waveform--listening"
                : ""
          }`}
          aria-hidden="true"
        >
          {WAVEFORM_MULTIPLIERS.map((mult, idx) => {
            const activeAmp =
              status === "connected" && (!isMuted || isSpeaking)
                ? Math.max(0.14, Math.min(1, audioLevel * mult * 1.4 + 0.12))
                : 0.14;
            return (
              <span
                key={idx}
                className="waveform__bar"
                style={{
                  transform: `scaleY(${activeAmp.toFixed(2)})`,
                }}
              />
            );
          })}
        </div>

        <div className="voice-controls">
          {!isSessionActive ? (
            <button
              type="button"
              className="voice-btn voice-btn--primary"
              onClick={() => void startVoiceSession(false)}
            >
              Start Conversation
            </button>
          ) : (
            <button
              type="button"
              className="voice-btn voice-btn--danger"
              onClick={() => void handleStopConversation()}
            >
              Stop Conversation
            </button>
          )}

          <button
            type="button"
            className={`voice-btn voice-btn--secondary${
              isMuted ? " voice-btn--muted" : ""
            }`}
            onClick={handleToggleMute}
            disabled={status !== "connected"}
          >
            {isMuted ? "Unmute Mic" : "Mute Mic"}
          </button>

          <button
            type="button"
            className="clear-chat-btn"
            onClick={() => {
              setTranscript([]);
              setToolActivities([]);
              if (status === "error") {
                setErrorMessage(null);
              }
            }}
            disabled={
              transcript.length === 0 &&
              toolActivities.length === 0 &&
              !errorMessage
            }
          >
            Clear transcript
          </button>
        </div>
      </div>

      {(latestUserQuestion || latestTool || latestAssistantReply) && (
        <div className="insight-spotlight" aria-live="polite">
          <div className="insight-spotlight__header">
            <span className="tool-activity-panel__title">
              Voice Query &amp; Business Insight
            </span>
            {latestTool && (
              <span
                className={`tool-status-pill tool-status-pill--${latestTool.status}`}
              >
                {TOOL_LABELS[latestTool.toolName] ?? latestTool.toolName} ·{" "}
                {TOOL_STATUS_LABELS[latestTool.status]}
              </span>
            )}
          </div>

          {latestUserQuestion && (
            <div className="insight-row">
              <span className="insight-row__label">User question</span>
              <p className="insight-row__value">{latestUserQuestion.text}</p>
            </div>
          )}

          {latestTool && (
            <div className="insight-row">
              <span className="insight-row__label">
                Function called (<code>{latestTool.toolName}</code>)
              </span>
              <p className="insight-row__value">{latestTool.summary}</p>
              {latestTool.metrics && Object.keys(latestTool.metrics).length > 0 && (
                <div className="insight-metrics">
                  {Object.entries(latestTool.metrics).map(([label, val]) => (
                    <span key={label} className="insight-metric-pill">
                      <strong>{label}:</strong> {String(val)}
                    </span>
                  ))}
                </div>
              )}
            </div>
          )}

          {(latestTool?.insight || latestAssistantReply) && (
            <div className="insight-row">
              <span className="insight-row__label">
                Gemini summarized insight &amp; spoken response
              </span>
              <p className="insight-row__value">
                {latestAssistantReply?.text || latestTool?.insight}
              </p>
              {latestAssistantReply &&
                latestTool?.insight &&
                latestAssistantReply.text !== latestTool.insight && (
                  <p className="insight-row__subnote">
                    Database insight: {latestTool.insight}
                  </p>
                )}
            </div>
          )}
        </div>
      )}

      {toolActivities.length > 0 && (
        <div className="tool-activity-panel" aria-live="polite">
          <div className="tool-activity-panel__header">
            <span className="tool-activity-panel__title">
              Read-Only Database Lookups
            </span>
          </div>
          <div className="tool-activity-list">
            {toolActivities.map((item) => (
              <div key={item.id} className="tool-activity-card">
                <div className="tool-activity-card__top">
                  <span className="tool-name-badge">
                    {TOOL_LABELS[item.toolName] ?? item.toolName} ·{" "}
                    <code>{item.toolName}</code>
                  </span>
                  <span
                    className={`tool-status-pill tool-status-pill--${item.status}`}
                  >
                    {TOOL_STATUS_LABELS[item.status]}
                  </span>
                </div>
                <p className="tool-activity-card__summary">{item.summary}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {errorMessage && (
        <div className="chat-error" role="alert">
          <span>{errorMessage}</span>
          <button
            type="button"
            className="chat-error__dismiss"
            onClick={() => setErrorMessage(null)}
            aria-label="Dismiss voice error"
          >
            ×
          </button>
        </div>
      )}

      <div className="voice-transcript" role="log" aria-live="polite">
        {transcript.length === 0 ? (
          <div className="chat-empty">
            <p className="chat-empty__title">Voice transcript will appear here</p>
            <p className="chat-empty__desc">
              Try saying &ldquo;Hello AI_ShopNow&rdquo; or asking a question in
              English or Telugu. Start speaking anytime to interrupt Gemini.
            </p>
          </div>
        ) : (
          transcript.map((item) => (
            <div key={item.id} className={`chat-row chat-row--${item.role}`}>
              <div className={`chat-bubble chat-bubble--${item.role}`}>
                <div className="chat-bubble__meta">
                  <span>
                    {item.role === "user" ? "You (Voice)" : "AI_ShopNow (Voice)"}
                  </span>
                  <span>
                    {item.interrupted ? "Interrupted · " : ""}
                    {item.timestamp}
                  </span>
                </div>
                <p className="chat-bubble__text">{item.text}</p>
              </div>
            </div>
          ))
        )}
        <div ref={transcriptEndRef} />
      </div>
    </section>
  );
}
