import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Bot,
  Box,
  CheckCircle2,
  Copy,
  Database,
  GitCompareArrows,
  Globe,
  Image as ImageIcon,
  Maximize2,
  Mic,
  MicOff,
  Minimize2,
  Minus,
  PackageCheck,
  ShieldCheck,
  ShoppingBag,
  ShoppingCart,
  Square,
  Star,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  Truck,
  User,
  Volume2,
  X,
  Zap,
} from "lucide-react";

import {
  cancelShopCheckoutApi,
  getVoiceWebSocketUrl,
  placeShopDemoOrderApi,
} from "../api/client";
import type { ViewerPresetAngle } from "../components/commerce/ProductViewer3D";
import { StudioImageGallery } from "../components/commerce/StudioImageGallery";

const ProductViewer3D = lazy(() =>
  import("../components/commerce/ProductViewer3D").then((m) => ({
    default: m.ProductViewer3D,
  })),
);
import {
  getFriendlyMicError,
  type MicrophoneController,
  PcmAudioPlayer,
  startMicrophoneCapture,
} from "../audio/voiceAudio";
import type { ShopCartSummary, ShopProduct, ShopValidateCheckoutResponse } from "../types/commerce";
import type { ConfirmDialogState, PageId } from "../types/navigation";
import type { OverviewKPIs } from "../types/operations";
import type {
  VoiceConnectionStatus,
  VoiceServerEvent,
  VoiceToolActivityItem,
  VoiceTranscriptItem,
  VoiceUiEvent,
} from "../types/voice";
import { formatCurrency } from "../utils/format";
import {
  deriveVoiceDisplayAction,
  getVoiceConnectRetryDelayMs,
  isCheckoutValidForCart,
  reconcileCartState,
  shouldTriggerProductScroll,
  type VoiceDisplayState,
} from "../utils/voiceStateSync";

const LEFT_BARS = [0.28, 0.45, 0.7, 0.92, 0.62, 0.85, 0.54, 0.78, 0.4, 0.64, 0.34];
const RIGHT_BARS = [0.34, 0.64, 0.4, 0.78, 0.54, 0.85, 0.62, 0.92, 0.7, 0.45, 0.28];

const QUICK_VOICE_QUESTIONS = [
  "Show me laptops under ₹60,000 for programming.",
  "Show me men's cotton shirts under ₹1,000 in blue colour.",
  "I prefer black colour and my budget is ₹2,000.",
  "Show me this product in 3D and rotate it.",
  "Compare the first two products.",
  "Find a cheaper alternative.",
  "Add the second product to my cart.",
  "Show me my cart.",
  "Confirm my order.",
];

const VOICE_OPTIONS = ["Puck", "Aoede", "Kore", "Charon", "Fenrir"] as const;
const LANGUAGE_OPTIONS = ["English", "Telugu", "Hindi", "Kannada", "Tamil"] as const;

interface InternalTranscriptItem extends VoiceTranscriptItem {
  isInterim?: boolean;
}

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

    return [
      ...items.slice(0, -1),
      { ...last, text: nextText, finished, isInterim: interim },
    ];
  }

  return [
    ...items,
    {
      id: createId(),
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

interface VoiceAssistantPageProps {
  kpis: OverviewKPIs | null;
  selectedLanguage: string;
  onChangeLanguage: (lang: string) => void;
  selectedVoice: string;
  onChangeVoice: (voice: string) => void;
  onNotify: (title: string, tone?: "success" | "info" | "error") => void;
  onRequestConfirm: (dialog: ConfirmDialogState) => void;
  cart?: ShopCartSummary | null;
  catalogCount?: number;
  demoOrdersCount?: number;
  initialVoicePrompt?: string | null;
  onClearInitialPrompt?: () => void;
  onOpenProduct?: (productId: string) => void;
  onAddProductToCart?: (product: ShopProduct, variant?: string, color?: string) => void;
  onBuyNowProduct?: (product: ShopProduct, variant?: string, color?: string) => void;
  onSyncShoppingState?: () => void;
  onTrackOrder?: (orderCode: string) => void;
  onNavigate?: (page: PageId) => void;
  onUiControlEvent?: (event: VoiceUiEvent) => void;
  isDrawerMode?: boolean;
  autoStartNonce?: number;
  onMinimizeDrawer?: () => void;
  onCloseDrawer?: () => void;
  onVoiceStateChange?: (state: {
    active: boolean;
    speaking: boolean;
    muted: boolean;
    status: VoiceConnectionStatus;
  }) => void;
}

export function VoiceAssistantPage({
  selectedLanguage,
  onChangeLanguage,
  selectedVoice,
  onChangeVoice,
  onNotify,
  onRequestConfirm,
  cart = null,
  catalogCount = 100,
  demoOrdersCount = 0,
  initialVoicePrompt = null,
  onClearInitialPrompt,
  onOpenProduct,
  onAddProductToCart,
  onBuyNowProduct,
  onSyncShoppingState,
  onTrackOrder,
  onNavigate,
  onUiControlEvent,
  isDrawerMode = false,
  autoStartNonce = 0,
  onMinimizeDrawer,
  onCloseDrawer,
  onVoiceStateChange,
}: VoiceAssistantPageProps) {
  const [status, setStatus] = useState<VoiceConnectionStatus>("disconnected");
  const [isMuted, setIsMuted] = useState<boolean>(false);
  const [isSpeaking, setIsSpeaking] = useState<boolean>(false);
  const [audioLevel, setAudioLevel] = useState<number>(0);
  const [autoScroll, setAutoScroll] = useState<boolean>(true);
  const [expandedTranscript, setExpandedTranscript] = useState<boolean>(false);
  const [feedbackVote, setFeedbackVote] = useState<"up" | "down" | null>(null);
  const [transcript, setTranscript] = useState<InternalTranscriptItem[]>([]);
  const [toolActivities, setToolActivities] = useState<VoiceToolActivityItem[]>([]);
  const [productDisplay, setProductDisplay] = useState<VoiceDisplayState | null>(null);
  const [comparisonHighlights, setComparisonHighlights] = useState<
    Extract<VoiceUiEvent, { kind: "product_comparison" }>["highlights"] | null
  >(null);
  const [viewerColor, setViewerColor] = useState<string | null>(null);
  const [spotlightSize, setSpotlightSize] = useState<string>("");
  const [spotlightColor, setSpotlightColor] = useState<string>("");
  const [checkoutBanner, setCheckoutBanner] = useState<
    | { kind: "checkout_pending"; checkout: ShopValidateCheckoutResponse }
    | { kind: "checkout_cancelled"; cart: ShopCartSummary }
    | { kind: "order_created"; order: Extract<VoiceUiEvent, { kind: "order_created" }>["order"] }
    | null
  >(null);
  const [liveCartOverride, setLiveCartOverride] = useState<ShopCartSummary | null>(null);
  const [inline3dRotate, setInline3dRotate] = useState<boolean>(true);
  const [inlinePreset, setInlinePreset] = useState<{ preset: ViewerPresetAngle; nonce: number } | null>(null);
  const [inlineZoom, setInlineZoom] = useState<{ direction: "in" | "out"; nonce: number } | null>(null);
  const [inlineViewTab, setInlineViewTab] = useState<"3d" | "photos">("3d");
  const [sessionPrefs, setSessionPrefs] = useState<{
    preferred_color?: string | null;
    preferred_budget?: number | null;
    preferred_size?: string | null;
    preferred_category?: string | null;
  } | null>(null);
  const [volumeBoosted, setVolumeBoosted] = useState<boolean>(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const micRef = useRef<MicrophoneController | null>(null);
  const playerRef = useRef<PcmAudioPlayer | null>(null);
  const manualStopRef = useRef<boolean>(false);
  const sessionTokenRef = useRef<number>(0);
  const wsLiveReadyRef = useRef<boolean>(false);
  const isMutedRef = useRef<boolean>(false);
  const volumeBoostedRef = useRef<boolean>(true);
  const reconnectAttemptsRef = useRef<number>(0);
  const reconnectTimerRef = useRef<number | null>(null);
  const transcriptBoxRef = useRef<HTMLDivElement | null>(null);
  const visualStageRef = useRef<HTMLElement | null>(null);
  const displaySeqRef = useRef<number>(0);
  const lastScrolledSeqRef = useRef<number>(0);
  const micLevelRef = useRef<number>(0);
  const speakerLevelRef = useRef<number>(0);
  const pendingPromptRef = useRef<string | null>(null);
  const lastAutoStartNonceRef = useRef<number>(0);

  const effectiveCart = reconcileCartState(liveCartOverride, cart) ?? cart;

  useEffect(() => {
    if (!autoScroll || !transcriptBoxRef.current) {
      return;
    }
    const container = transcriptBoxRef.current;
    container.scrollTo({ top: container.scrollHeight, behavior: "smooth" });
  }, [transcript, autoScroll]);

  useEffect(() => {
    const seq = productDisplay?.seq ?? 0;
    if (!shouldTriggerProductScroll(seq, lastScrolledSeqRef.current)) {
      return;
    }
    lastScrolledSeqRef.current = seq;
    const raf = window.requestAnimationFrame(() => {
      visualStageRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
    return () => window.cancelAnimationFrame(raf);
  }, [productDisplay?.seq]);

  useEffect(() => {
    const focus = productDisplay?.focusProduct;
    if (focus) {
      setSpotlightSize(focus.sizes[0] ?? "Standard");
      setSpotlightColor(viewerColor || focus.colors?.[0] || "");
    }
  }, [productDisplay?.focusProduct?.id, viewerColor]);

  useEffect(() => {
    if (
      checkoutBanner?.kind === "checkout_pending" &&
      !isCheckoutValidForCart(checkoutBanner.checkout, effectiveCart)
    ) {
      setCheckoutBanner(null);
    }
  }, [checkoutBanner, effectiveCart]);

  const cleanupResources = useCallback(async (sendStopSignal: boolean) => {
    sessionTokenRef.current += 1;
    wsLiveReadyRef.current = false;
    isMutedRef.current = false;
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
    async (options?: {
      isReconnect?: boolean;
      voice?: string;
      language?: string;
      initialPrompt?: string;
    }) => {
      const isReconnect = Boolean(options?.isReconnect);
      const voiceToUse = options?.voice ?? selectedVoice;
      const languageToUse = options?.language ?? selectedLanguage;
      if (options?.initialPrompt) {
        pendingPromptRef.current = options.initialPrompt;
      }

      if (!isReconnect) {
        manualStopRef.current = false;
        reconnectAttemptsRef.current = 0;
        setErrorMessage(null);
      }

      if (wsRef.current || micRef.current || playerRef.current) {
        await cleanupResources(false);
      }
      const mySessionToken = ++sessionTokenRef.current;
      wsLiveReadyRef.current = false;
      setStatus(isReconnect ? "reconnecting" : "connecting");

      // Prepare AudioContext synchronously inside user click gesture so mobile browsers unlock full speaker volume.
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
        { boosted: volumeBoostedRef.current },
      );
      playerRef.current = player;
      void player.prepare().catch(() => undefined);

      // Launch WebSocket handshake immediately in parallel with microphone initialization for <2s connect.
      const wsUrl = getVoiceWebSocketUrl({
        voice: voiceToUse,
        language: languageToUse,
        mode: "shopping",
        sessionId: "default",
      });
      const ws = new WebSocket(wsUrl);
      ws.binaryType = "arraybuffer";
      wsRef.current = ws;

      let receivedFatalError = false;

      void startMicrophoneCapture(
        (pcmBuffer) => {
          const socket = wsRef.current;
          if (
            sessionTokenRef.current === mySessionToken &&
            wsLiveReadyRef.current &&
            socket &&
            socket.readyState === WebSocket.OPEN
          ) {
            socket.send(pcmBuffer);
          }
        },
        (level) => {
          micLevelRef.current = level;
          setAudioLevel(Math.max(level, speakerLevelRef.current));
        },
      )
        .then((mic) => {
          if (
            sessionTokenRef.current !== mySessionToken ||
            manualStopRef.current ||
            receivedFatalError
          ) {
            void mic.stop();
            return;
          }
          micRef.current = mic;
          if (isMutedRef.current) {
            mic.setMuted(true);
          }
        })
        .catch(async (error) => {
          if (sessionTokenRef.current !== mySessionToken) {
            return;
          }
          const friendly = getFriendlyMicError(error);
          manualStopRef.current = true;
          setErrorMessage(friendly);
          setStatus("error");
          onNotify(friendly, "error");
          await cleanupResources(false);
        });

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
          if (payload.status === "connected") {
            wsLiveReadyRef.current = true;
            reconnectAttemptsRef.current = 0;
            setErrorMessage(null);
            setStatus("connected");

            if (pendingPromptRef.current) {
              const prompt = pendingPromptRef.current;
              pendingPromptRef.current = null;
              setTranscript((prev) => [
                ...prev,
                {
                  id: createId(),
                  role: "user",
                  text: prompt,
                  timestamp: nowTime(),
                  finished: true,
                },
              ]);
              ws.send(JSON.stringify({ type: "text_prompt", text: prompt }));
            }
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

        if (payload.type === "tool_status") {
          const callId = payload.call_id || createId();
          const summaryText =
            payload.summary || `Querying ${payload.tool_name}...`;

          setToolActivities((prev) => {
            const idx = prev.findIndex(
              (item) =>
                item.callId === callId &&
                (payload.status !== "running" || item.toolName === payload.tool_name),
            );
            const nextItem: VoiceToolActivityItem = {
              id: idx >= 0 ? prev[idx].id : createId(),
              callId,
              toolName:
                payload.tool_name === "cancelled" && idx >= 0
                  ? prev[idx].toolName
                  : payload.tool_name,
              status: payload.status,
              found: payload.found,
              summary: summaryText,
              insight: payload.insight,
              metrics: payload.metrics,
              timestamp: nowTime(),
            };
            if (idx >= 0) {
              const updated = [...prev];
              updated[idx] = nextItem;
              return updated;
            }
            return [...prev.slice(-6), nextItem];
          });
          return;
        }

        if (payload.type === "ui_event") {
          const evt = payload.event;
          onUiControlEvent?.(evt);

          if (evt.kind === "language_changed") {
            onChangeLanguage(evt.language);
            return;
          }

          if (evt.kind === "preferences_updated") {
            setSessionPrefs(evt.preferences);
          } else if (evt.kind === "cart_updated") {
            setLiveCartOverride((prev) => reconcileCartState(prev, evt.cart));
            setCheckoutBanner((prev) => (prev?.kind === "checkout_pending" ? null : prev));
            onSyncShoppingState?.();
          } else if (evt.kind === "checkout_pending") {
            if (evt.checkout.cart) {
              setLiveCartOverride((prev) => reconcileCartState(prev, evt.checkout.cart ?? null));
            }
            setCheckoutBanner({ kind: "checkout_pending", checkout: evt.checkout });
            onSyncShoppingState?.();
          } else if (evt.kind === "checkout_cancelled") {
            setLiveCartOverride((prev) => reconcileCartState(prev, evt.cart));
            setCheckoutBanner({ kind: "checkout_cancelled", cart: evt.cart });
            onSyncShoppingState?.();
          } else if (evt.kind === "order_created") {
            if (evt.cart) {
              setLiveCartOverride((prev) => reconcileCartState(prev, evt.cart ?? null));
            }
            setCheckoutBanner({ kind: "order_created", order: evt.order });
            onSyncShoppingState?.();
          } else {
            const nextDisplay = deriveVoiceDisplayAction(evt, displaySeqRef.current);
            if (nextDisplay) {
              displaySeqRef.current = nextDisplay.seq;
              setProductDisplay(nextDisplay);
              if (evt.kind === "product_comparison") {
                setComparisonHighlights(evt.highlights ?? null);
              } else {
                setComparisonHighlights(null);
              }
              if (evt.kind === "viewer_control") {
                const act = evt.action;
                setViewerColor(evt.selected_color ?? null);
                if (evt.product?.model_3d_url && act !== "photos") {
                  setInlineViewTab("3d");
                } else if (act === "photos" || !evt.product?.model_3d_url) {
                  setInlineViewTab("photos");
                }
                if (act === "rotate") setInline3dRotate(true);
                if (act === "stop_rotate") setInline3dRotate(false);
                if (act === "angle_front") setInlinePreset({ preset: "front", nonce: Date.now() });
                if (act === "angle_side") setInlinePreset({ preset: "side", nonce: Date.now() });
                if (act === "angle_back") setInlinePreset({ preset: "back", nonce: Date.now() });
                if (act === "angle_top") setInlinePreset({ preset: "top", nonce: Date.now() });
                if (act === "reset_view") setInlinePreset({ preset: "reset", nonce: Date.now() });
                if (act === "zoom_in") setInlineZoom({ direction: "in", nonce: Date.now() });
                if (act === "zoom_out") setInlineZoom({ direction: "out", nonce: Date.now() });
              } else if (evt.kind === "product_detail") {
                setViewerColor(null);
                setInlineViewTab(evt.product.model_3d_url ? "3d" : "photos");
              } else {
                setViewerColor(null);
                if (nextDisplay.focusProduct) {
                  setInlineViewTab(nextDisplay.focusProduct.model_3d_url ? "3d" : "photos");
                }
              }
            } else if (evt.kind === "viewer_control" && evt.action === "open_cart" && evt.cart) {
              setLiveCartOverride((prev) => reconcileCartState(prev, evt.cart ?? null));
            }
          }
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
        if (!manualStopRef.current && !receivedFatalError && reconnectAttemptsRef.current >= 5) {
          setErrorMessage(
            "Unable to reach the AI Voice server. Please try again shortly.",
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

        if (reconnectAttemptsRef.current < 5) {
          const delayMs = getVoiceConnectRetryDelayMs(reconnectAttemptsRef.current);
          reconnectAttemptsRef.current += 1;
          wsLiveReadyRef.current = false;
          setStatus("reconnecting");
          setErrorMessage(null);
          reconnectTimerRef.current = window.setTimeout(() => {
            void startVoiceSession({
              isReconnect: true,
              voice: voiceToUse,
              language: languageToUse,
            });
          }, delayMs);
        } else {
          void cleanupResources(false);
          setStatus("error");
          setErrorMessage(
            "Voice connection could not be reached. Click the microphone orb to try again.",
          );
        }
      };
    },
    [cleanupResources, onChangeLanguage, onNotify, onSyncShoppingState, onUiControlEvent, selectedLanguage, selectedVoice],
  );

  async function handleStopConversation() {
    manualStopRef.current = true;
    await cleanupResources(true);
    setStatus("disconnected");
    onNotify("Voice session stopped", "info");
  }

  function handleToggleMute() {
    const nextMuted = !isMuted;
    isMutedRef.current = nextMuted;
    setIsMuted(nextMuted);
    micRef.current?.setMuted(nextMuted);

    if (nextMuted && wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "audio_stream_end" }));
    }
    onNotify(nextMuted ? "Microphone muted" : "Microphone unmuted", "info");
  }

  function handleQuickQuestion(question: string) {
    if (status === "connected" && wsRef.current?.readyState === WebSocket.OPEN) {
      setFeedbackVote(null);
      setTranscript((prev) => [
        ...prev,
        {
          id: createId(),
          role: "user",
          text: question,
          timestamp: nowTime(),
          finished: true,
        },
      ]);
      wsRef.current.send(JSON.stringify({ type: "text_prompt", text: question }));
    } else {
      void startVoiceSession({ initialPrompt: question });
    }
  }

  function handleVoiceChange(nextVoice: string) {
    onChangeVoice(nextVoice);
    if (status === "connected") {
      onNotify(`Switching voice to ${nextVoice}...`, "info");
      void startVoiceSession({ voice: nextVoice, language: selectedLanguage });
    }
  }

  function handleLanguageChange(nextLanguage: string) {
    onChangeLanguage(nextLanguage);
    if (status === "connected" && wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(
        JSON.stringify({ type: "set_language", language: nextLanguage }),
      );
      onNotify(`Switched voice language to ${nextLanguage}`, "success");
    } else if (status === "connected") {
      onNotify(`Switching language to ${nextLanguage}...`, "info");
      void startVoiceSession({ voice: selectedVoice, language: nextLanguage });
    }
  }

  const isSessionActive =
    status === "connected" ||
    status === "connecting" ||
    status === "reconnecting";

  useEffect(() => {
    onVoiceStateChange?.({
      active: isSessionActive,
      speaking: isSpeaking,
      muted: isMuted,
      status,
    });
  }, [isSessionActive, isSpeaking, isMuted, status, onVoiceStateChange]);

  useEffect(() => {
    if (initialVoicePrompt) {
      const promptToSend = initialVoicePrompt;
      onClearInitialPrompt?.();
      lastAutoStartNonceRef.current = autoStartNonce;
      handleQuickQuestion(promptToSend);
      return;
    }
    if (autoStartNonce > lastAutoStartNonceRef.current) {
      lastAutoStartNonceRef.current = autoStartNonce;
      if (!isSessionActive) {
        void startVoiceSession();
      }
    }
  }, [initialVoicePrompt, autoStartNonce, isSessionActive, onClearInitialPrompt, startVoiceSession]);

  function handleClearTranscript() {
    onRequestConfirm({
      title: "Clear voice transcript?",
      message:
        "This removes the current conversation transcript and database lookup cards from your screen.",
      confirmLabel: "Clear Transcript",
      onConfirm: () => {
        setTranscript([]);
        setToolActivities([]);
        setErrorMessage(null);
        onNotify("Transcript cleared", "info");
      },
    });
  }

  async function handleCopyReply(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      onNotify("Response copied to clipboard", "success");
    } catch {
      onNotify("Could not copy response", "error");
    }
  }

  const latestUser = [...transcript].reverse().find((t) => t.role === "user");
  const latestAi = [...transcript].reverse().find((t) => t.role === "assistant");
  const latestTool = toolActivities[toolActivities.length - 1];
  const runningTool = toolActivities.find((t) => t.status === "running");

  const stageStatusText =
    status === "connecting" || status === "reconnecting"
      ? "Connecting to AI Voice..."
      : status !== "connected"
        ? "Tap the orb to start speaking"
        : runningTool
          ? `Querying ${runningTool.toolName}...`
          : isSpeaking
            ? "AI Voice Speaking..."
            : isMuted
              ? "Microphone Muted"
              : "Listening...";

  const orbStateClass = isSpeaking
    ? "voice-orb--speaking"
    : status === "connected" && !isMuted
      ? "voice-orb--listening"
      : "";

  return (
    <div className={isDrawerMode ? "page-stack voice-drawer-body" : "page-stack"}>
      {isDrawerMode && (
        <div className="voice-drawer-header">
          <div className="title-with-icon">
            <span className="voice-drawer-header__icon">
              <Mic size={16} />
            </span>
            <div>
              <strong>AI Voice</strong>
              <span className="mini-sub" style={{ display: "block" }}>
                Active right on this page · {selectedLanguage}
              </span>
            </div>
          </div>
          <div className="btn-row">
            {onMinimizeDrawer && (
              <button
                type="button"
                className="icon-btn"
                onClick={onMinimizeDrawer}
                title="Minimize AI Voice while browsing this page"
                aria-label="Minimize AI Voice"
              >
                <Minus size={16} />
              </button>
            )}
            <button
              type="button"
              className="icon-btn"
              onClick={() => {
                void handleStopConversation();
                onCloseDrawer?.();
              }}
              title="Stop and close AI Voice"
              aria-label="Close AI Voice"
            >
              <X size={16} />
            </button>
          </div>
        </div>
      )}
      <div className="voice-hero-grid">
        {/* Left: Glowing Microphone Orb & Dual Waveform Stage */}
        <section className="glass-card voice-stage-card">
          <div className="voice-stage-card__top">
            <span className={`conn-pill${status === "connected" ? " conn-pill--ok" : ""}`}>
              <span className="status-dot" />
              {status === "connected"
                ? "Connected · AI Voice"
                : status === "connecting"
                  ? "Connecting..."
                  : status === "reconnecting"
                    ? "Reconnecting..."
                    : "Ready · AI Voice"}
            </span>
            {runningTool && (
              <span className="badge badge--info">
                Running {runningTool.toolName}...
              </span>
            )}
          </div>

          <div className="orb-stage">
            <div className="waveform-wing" aria-hidden="true">
              {LEFT_BARS.map((mult, idx) => {
                const scale =
                  status === "connected" && (!isMuted || isSpeaking)
                    ? Math.max(0.18, Math.min(1, audioLevel * mult * 1.5 + 0.16))
                    : 0.18;
                return (
                  <span
                    key={idx}
                    className={`wing-bar${
                      isSpeaking
                        ? " wing-bar--speaking"
                        : status === "connected" && !isMuted
                          ? " wing-bar--listening"
                          : ""
                    }`}
                    style={{ transform: `scaleY(${scale.toFixed(2)})` }}
                  />
                );
              })}
            </div>

            <button
              type="button"
              className={`voice-orb ${orbStateClass}`}
              onClick={() =>
                isSessionActive
                  ? void handleStopConversation()
                  : void startVoiceSession()
              }
              aria-label={
                isSessionActive ? "Stop Conversation" : "Start Conversation"
              }
            >
              <span className="voice-orb__ring" aria-hidden="true" />
              <span className="voice-orb__core">
                <Mic size={40} />
              </span>
            </button>

            <div className="waveform-wing" aria-hidden="true">
              {RIGHT_BARS.map((mult, idx) => {
                const scale =
                  status === "connected" && (!isMuted || isSpeaking)
                    ? Math.max(0.18, Math.min(1, audioLevel * mult * 1.5 + 0.16))
                    : 0.18;
                return (
                  <span
                    key={idx}
                    className={`wing-bar${
                      isSpeaking
                        ? " wing-bar--speaking"
                        : status === "connected" && !isMuted
                          ? " wing-bar--listening"
                          : ""
                    }`}
                    style={{ transform: `scaleY(${scale.toFixed(2)})` }}
                  />
                );
              })}
            </div>
          </div>

          <div className="voice-stage-caption">
            <strong>{stageStatusText}</strong>
            <div className="pulse-dots" aria-hidden="true">
              <span />
              <span />
              <span />
              <span />
              <span />
            </div>
          </div>

          <div className="voice-action-bar">
            <button
              type="button"
              className={`round-ctrl-btn${isMuted ? " round-ctrl-btn--warn" : ""}`}
              onClick={handleToggleMute}
              disabled={status !== "connected"}
              aria-label={isMuted ? "Unmute microphone" : "Mute microphone"}
              title={isMuted ? "Unmute Mic" : "Mute Mic"}
            >
              {isMuted ? <MicOff size={18} /> : <Mic size={18} />}
            </button>

            {!isSessionActive ? (
              <button
                type="button"
                className="btn-primary btn-primary--pill"
                onClick={() => void startVoiceSession()}
              >
                <Mic size={16} />
                Start Conversation
              </button>
            ) : (
              <button
                type="button"
                className="stop-square-btn"
                onClick={() => void handleStopConversation()}
                aria-label="Stop Conversation"
                title="Stop Conversation"
              >
                <Square size={18} fill="currentColor" />
              </button>
            )}

            <button
              type="button"
              className={`round-ctrl-btn${volumeBoosted ? " round-ctrl-btn--active" : ""}`}
              onClick={() => {
                const next = !volumeBoosted;
                volumeBoostedRef.current = next;
                setVolumeBoosted(next);
                playerRef.current?.setVolumeBoost(next);
                onNotify(
                  next
                    ? "Phone / Speaker Voice Boost ON (Loud Mode)"
                    : "Standard Speaker Volume",
                  "info",
                );
              }}
              aria-pressed={volumeBoosted}
              aria-label={volumeBoosted ? "Speaker Loud Boost ON" : "Standard Speaker Volume"}
              title={volumeBoosted ? "Loud Boost ON (Tap to switch to normal)" : "Tap for Loud Phone Boost"}
            >
              <Volume2 size={18} />
            </button>
          </div>
        </section>

        {/* Right: Active Question + Spoken AI Response + Tool Metadata */}
        <section className="glass-card voice-dialog-card">
          <div className="voice-dialog-stack">
            <div className="voice-bubble-user">
              <span className="voice-avatar voice-avatar--user">
                <User size={15} />
              </span>
              <div className="voice-bubble-user__body">
                <p>
                  {latestUser?.text ||
                    "Ask what you need by voice—e.g. 'Show me laptops under ₹60,000' or 'Show me this product in 3D'"}
                </p>
                <span className="voice-time">
                  {latestUser?.timestamp || "Waiting for speech"}
                </span>
              </div>
            </div>

            <div className="voice-bubble-ai">
              <div className="voice-bubble-ai__head">
                <div className="voice-ai-brand">
                  <span className="voice-avatar voice-avatar--ai">
                    <Bot size={15} />
                  </span>
                  <strong>AI_ShopNow</strong>
                </div>
                <span className="voice-time">{latestAi?.timestamp || "AI Voice"}</span>
              </div>

              <p className="voice-bubble-ai__text">
                {latestAi?.text ||
                  latestTool?.insight ||
                  "Start a conversation or tap any prompt below. AI_ShopNow will search our catalog and speak back in real time."}
              </p>

              {latestTool && (
                <div className="voice-meta-pills">
                  <span className="meta-pill meta-pill--cyan">
                    <Database size={12} />
                    Data: {latestTool.toolName}
                  </span>
                  <span
                    className={`meta-pill ${
                      latestTool.status === "completed"
                        ? "meta-pill--green"
                        : "meta-pill--warn"
                    }`}
                  >
                    <CheckCircle2 size={12} />
                    {latestTool.status === "completed"
                      ? "Query Executed"
                      : latestTool.status}
                  </span>
                  {latestTool.summary && (
                    <span className="meta-pill meta-pill--purple">
                      {latestTool.summary}
                    </span>
                  )}
                </div>
              )}

              <div className="voice-bubble-ai__actions">
                <div className="voice-bubble-ai__tools">
                  <button
                    type="button"
                    className="icon-chip-btn"
                    onClick={() =>
                      latestAi?.text
                        ? void handleCopyReply(latestAi.text)
                        : onNotify("No spoken reply to copy yet", "info")
                    }
                    title="Copy response"
                    aria-label="Copy response"
                  >
                    <Copy size={14} />
                  </button>
                  <button
                    type="button"
                    className={`icon-chip-btn${feedbackVote === "up" ? " icon-chip-btn--active" : ""}`}
                    onClick={() => {
                      setFeedbackVote("up");
                      onNotify("Marked response helpful", "success");
                    }}
                    title="Helpful response"
                    aria-label="Mark helpful"
                  >
                    <ThumbsUp size={14} />
                  </button>
                  <button
                    type="button"
                    className={`icon-chip-btn${feedbackVote === "down" ? " icon-chip-btn--active" : ""}`}
                    onClick={() => {
                      setFeedbackVote("down");
                      onNotify("Feedback recorded for review", "info");
                    }}
                    title="Needs improvement"
                    aria-label="Needs improvement"
                  >
                    <ThumbsDown size={14} />
                  </button>
                </div>

                <button
                  type="button"
                  className="icon-chip-btn"
                  onClick={() => setExpandedTranscript((prev) => !prev)}
                  title="Toggle expanded transcript"
                  aria-label="Toggle expanded transcript"
                >
                  {expandedTranscript ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
                </button>
              </div>
            </div>
          </div>
        </section>
      </div>

      {errorMessage && (
        <div className="glass-card error-card" role="alert">
          <div className="error-card__content">
            <AlertTriangle size={18} className="text-danger" />
            <span>{errorMessage}</span>
          </div>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => setErrorMessage(null)}
          >
            Dismiss
          </button>
        </div>
      )}

      {sessionPrefs &&
        (sessionPrefs.preferred_color ||
          sessionPrefs.preferred_budget ||
          sessionPrefs.preferred_size ||
          sessionPrefs.preferred_category) && (
          <div className="glass-inset pref-session-bar">
            <strong>Current Session Preferences:</strong>
            {sessionPrefs.preferred_color && (
              <span className="pill-badge pill-badge--cyan">Colour: {sessionPrefs.preferred_color}</span>
            )}
            {sessionPrefs.preferred_budget && (
              <span className="pill-badge pill-badge--cyan">
                Budget: {formatCurrency(sessionPrefs.preferred_budget)}
              </span>
            )}
            {sessionPrefs.preferred_size && (
              <span className="pill-badge pill-badge--cyan">Size: {sessionPrefs.preferred_size}</span>
            )}
            {sessionPrefs.preferred_category && (
              <span className="pill-badge pill-badge--cyan">{sessionPrefs.preferred_category}</span>
            )}
            <span className="mini-sub">(Active for this shopping session)</span>
          </div>
        )}

      {/* Live Voice Shopping Interactive Visual Stage (Product Display / Synced Cart / Checkout / Order) */}
      {(productDisplay ||
        checkoutBanner ||
        (effectiveCart && effectiveCart.item_count > 0)) && (
        <section
          ref={visualStageRef}
          className="glass-card section-card voice-visual-stage"
          aria-label="Live Voice Results and Cart Stage"
        >
          {productDisplay?.mode === "detail" && productDisplay.focusProduct && (
            <div className="voice-product-spotlight voice-spotlight--highlighted">
              <div className="voice-product-spotlight__viewer">
                {productDisplay.focusProduct.model_3d_url && (
                  <div className="viewer-mode-tabs">
                    <button
                      type="button"
                      className={`viewer-mode-tab${inlineViewTab === "3d" ? " viewer-mode-tab--active" : ""}`}
                      onClick={() => setInlineViewTab("3d")}
                    >
                      <Box size={14} /> 3D View (.glb)
                    </button>
                    <button
                      type="button"
                      className={`viewer-mode-tab${inlineViewTab === "photos" ? " viewer-mode-tab--active" : ""}`}
                      onClick={() => setInlineViewTab("photos")}
                    >
                      <ImageIcon size={14} /> Photos
                    </button>
                  </div>
                )}

                {productDisplay.focusProduct.model_3d_url && inlineViewTab === "3d" ? (
                  <Suspense
                    fallback={
                      <div className="viewer3d-stage">
                        <div className="viewer3d-overlay">
                          <div className="viewer3d-spinner" />
                          <span>Preparing 3D Viewer...</span>
                        </div>
                      </div>
                    }
                  >
                    <ProductViewer3D
                      modelUrl={productDisplay.focusProduct.model_3d_url}
                      productTitle={productDisplay.focusProduct.title}
                      autoRotate={inline3dRotate}
                      onToggleAutoRotate={setInline3dRotate}
                      presetSignal={inlinePreset}
                      zoomSignal={inlineZoom}
                    />
                  </Suspense>
                ) : (
                  <StudioImageGallery
                    images={
                      productDisplay.focusProduct.images && productDisplay.focusProduct.images.length > 0
                        ? productDisplay.focusProduct.images
                        : [productDisplay.focusProduct.image_url]
                    }
                    productTitle={productDisplay.focusProduct.title}
                    has3dUnavailableNotice={!productDisplay.focusProduct.model_3d_url}
                  />
                )}
              </div>

              <div className="voice-product-spotlight__info">
                <div className="detail-tag-row">
                  <span className="pill-badge pill-badge--cyan">
                    {productDisplay.focusProduct.brand}
                  </span>
                  <span className="pill-badge pill-badge--purple">Requested Product</span>
                  <span className="flipkart-rating-pill">
                    {productDisplay.focusProduct.rating.toFixed(1)}{" "}
                    <Star size={11} fill="currentColor" />
                  </span>
                </div>
                <h3>{productDisplay.focusProduct.title}</h3>
                <div className="price-stack-row">
                  <strong className="quickview-price">
                    {formatCurrency(productDisplay.focusProduct.price)}
                  </strong>
                  <span className="mrp-strike">
                    {formatCurrency(productDisplay.focusProduct.mrp)}
                  </span>
                  <span className="save-green">
                    {productDisplay.focusProduct.discount_percent}% off
                  </span>
                </div>
                <p className="mini-sub">{productDisplay.focusProduct.description}</p>
                <div className="glass-inset detail-specs-box">
                  <div>
                    <strong>Highlights:</strong>{" "}
                    <span>{productDisplay.focusProduct.fabric_or_spec}</span>
                  </div>
                  {productDisplay.focusProduct.warranty && (
                    <div>
                      <strong>Warranty:</strong>{" "}
                      <span>{productDisplay.focusProduct.warranty}</span>
                    </div>
                  )}
                  {productDisplay.focusProduct.fit && (
                    <div>
                      <strong>Fit:</strong> <span>{productDisplay.focusProduct.fit}</span>
                    </div>
                  )}
                  {productDisplay.focusProduct.material && (
                    <div>
                      <strong>Material:</strong>{" "}
                      <span>{productDisplay.focusProduct.material}</span>
                    </div>
                  )}
                  <div className="delivery-micro-row">
                    <Truck size={14} className="text-cyan" />
                    <span>
                      {productDisplay.focusProduct.delivery_note} ·{" "}
                      {productDisplay.focusProduct.simulated_stock_qty} simulated units available
                    </span>
                  </div>
                </div>
                {productDisplay.focusProduct.sizes.length > 0 && (
                  <div className="size-chip-row">
                    {productDisplay.focusProduct.sizes.map((sz) => (
                      <button
                        key={sz}
                        type="button"
                        className={`size-chip${spotlightSize === sz ? " size-chip--active" : ""}`}
                        onClick={() => setSpotlightSize(sz)}
                      >
                        {sz}
                      </button>
                    ))}
                  </div>
                )}
                {productDisplay.focusProduct.colors && productDisplay.focusProduct.colors.length > 0 && (
                  <div className="size-chip-row">
                    {productDisplay.focusProduct.colors.map((clr) => (
                      <button
                        key={clr}
                        type="button"
                        className={`size-chip${spotlightColor === clr ? " size-chip--active" : ""}`}
                        onClick={() => setSpotlightColor(clr)}
                      >
                        {clr}
                      </button>
                    ))}
                  </div>
                )}
                <div className="btn-row">
                  <button
                    type="button"
                    className="btn-secondary btn-sm"
                    disabled={!productDisplay.focusProduct.in_stock}
                    onClick={() =>
                      onAddProductToCart?.(
                        productDisplay.focusProduct!,
                        spotlightSize || productDisplay.focusProduct!.sizes[0],
                        spotlightColor || productDisplay.focusProduct!.colors?.[0],
                      )
                    }
                  >
                    <ShoppingCart size={14} /> Add to Cart
                  </button>
                  <button
                    type="button"
                    className="btn-primary btn-sm"
                    disabled={!productDisplay.focusProduct.in_stock}
                    onClick={() =>
                      onBuyNowProduct?.(
                        productDisplay.focusProduct!,
                        spotlightSize || productDisplay.focusProduct!.sizes[0],
                        spotlightColor || productDisplay.focusProduct!.colors?.[0],
                      )
                    }
                  >
                    Buy Now
                  </button>
                  <button
                    type="button"
                    className="btn-secondary btn-sm"
                    onClick={() => onOpenProduct?.(productDisplay.focusProduct!.id)}
                  >
                    Open Product Page
                  </button>
                </div>
              </div>
            </div>
          )}

          {productDisplay?.mode === "list" && (
            <>
              <div className="card-header">
                <div className="title-with-icon">
                  <ShoppingBag size={18} className="text-cyan" />
                  <h3>
                    {productDisplay.title} ({productDisplay.items.length})
                  </h3>
                </div>
                <span className="mini-sub">
                  Say &ldquo;Show me the first product&rdquo;, &ldquo;Compare the first two&rdquo;, or &ldquo;Add the second product&rdquo;
                </span>
              </div>
              <div className="voice-rec-grid">
                {productDisplay.items.slice(0, 6).map((item, idx) => {
                  const isHighlighted = item.id === productDisplay.highlightedProductId;
                  return (
                    <article
                      key={item.id}
                      className={`glass-inset voice-rec-card${
                        isHighlighted ? " voice-rec-card--highlighted" : ""
                      }`}
                    >
                      <span className="voice-rec-index">
                        {isHighlighted ? `#${idx + 1} · Match` : `#${idx + 1}`}
                      </span>
                      <img
                        src={item.image_url}
                        alt={item.title}
                        className="voice-rec-card__img"
                      />
                      <div className="voice-rec-card__info">
                        <strong>{item.title}</strong>
                        <div className="mini-sub">
                          {item.brand} · {item.rating.toFixed(1)}★ · {item.simulated_stock_qty} in stock
                        </div>
                        <div className="mini-sub">{item.fabric_or_spec}</div>
                        <div className="price-stack-row">
                          <strong className="storefront-price">{formatCurrency(item.price)}</strong>
                          <span className="save-green">{item.discount_percent}% off</span>
                        </div>
                        <div className="btn-row">
                          <button
                            type="button"
                            className="btn-secondary btn-sm"
                            onClick={() =>
                              onAddProductToCart?.(item, item.sizes[0], item.colors?.[0])
                            }
                          >
                            <ShoppingCart size={13} /> Add
                          </button>
                          <button
                            type="button"
                            className="btn-primary btn-sm"
                            onClick={() =>
                              onBuyNowProduct?.(item, item.sizes[0], item.colors?.[0])
                            }
                          >
                            Buy Now
                          </button>
                          <button
                            type="button"
                            className="btn-secondary btn-sm"
                            onClick={() => onOpenProduct?.(item.id)}
                          >
                            Details
                          </button>
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            </>
          )}

          {productDisplay?.mode === "comparison" && (
            <>
              <div className="card-header">
                <div className="title-with-icon">
                  <GitCompareArrows size={18} className="text-cyan" />
                  <h3>Voice Product Comparison</h3>
                </div>
                {comparisonHighlights && (
                  <span className="pill-badge pill-badge--cyan">
                    Best Value: {comparisonHighlights.best_value_title}
                  </span>
                )}
              </div>
              <div className="table-scroll">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Product</th>
                      <th>Price</th>
                      <th>Rating</th>
                      <th>Specifications</th>
                      <th>Stock (Sim)</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {productDisplay.items.map((p) => (
                      <tr key={p.id}>
                        <td><strong>{p.title}</strong></td>
                        <td>{formatCurrency(p.price)}</td>
                        <td>{p.rating.toFixed(1)} <Star size={11} fill="currentColor" /></td>
                        <td>{p.fabric_or_spec}</td>
                        <td>{p.simulated_stock_qty} units</td>
                        <td>
                          <button
                            type="button"
                            className="btn-primary btn-sm"
                            onClick={() => onAddProductToCart?.(p, p.sizes[0], p.colors?.[0])}
                          >
                            Add
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}

          {effectiveCart && effectiveCart.item_count > 0 && (
            <div className="glass-inset voice-sync-cart-strip">
              <div className="title-row" style={{ justifyContent: "space-between", flexWrap: "wrap" }}>
                <div className="title-with-icon">
                  <ShoppingCart size={16} className="text-cyan" />
                  <strong>
                    Synced Cart · {effectiveCart.item_count} item(s) · Total{" "}
                    {formatCurrency(effectiveCart.total_amount)}
                  </strong>
                  {typeof effectiveCart.cart_version === "number" && (
                    <span className="pill-badge pill-badge--cyan">
                      v{effectiveCart.cart_version}
                    </span>
                  )}
                </div>
                <span
                  className={`badge ${
                    effectiveCart.requires_fresh_confirmation ? "badge--warn" : "badge--ok"
                  }`}
                >
                  {effectiveCart.requires_fresh_confirmation
                    ? "Fresh confirmation required before order"
                    : "Confirmation ready"}
                </span>
              </div>
              <div className="voice-sync-cart-lines">
                {effectiveCart.items.map((line) => (
                  <div
                    key={`${line.product_id}-${line.selected_variant}-${line.selected_color ?? ""}`}
                    className="voice-sync-cart-line"
                  >
                    <span>
                      <strong>{line.quantity} ×</strong> {line.title} ({line.selected_variant}
                      {line.selected_color ? `, ${line.selected_color}` : ""})
                    </span>
                    <strong>{formatCurrency(line.line_total)}</strong>
                  </div>
                ))}
              </div>
            </div>
          )}

          {checkoutBanner?.kind === "checkout_pending" &&
            isCheckoutValidForCart(checkoutBanner.checkout, effectiveCart) && (
              <div className="glass-inset checkout-confirm-card">
                <div className="title-row">
                  <ShieldCheck size={18} className="text-green" />
                  <h4>
                    Demo Order Summary Ready (Cart v{checkoutBanner.checkout.cart_version ?? effectiveCart?.cart_version ?? 0}) — Explicit Confirmation Required (
                    {checkoutBanner.checkout.checkout_id})
                  </h4>
                </div>
                <p className="mini-sub">{checkoutBanner.checkout.message}</p>
                <div className="btn-row">
                  <button
                    type="button"
                    className="btn-primary btn-sm"
                    onClick={() => {
                      void placeShopDemoOrderApi({
                        checkout_id: checkoutBanner.checkout.checkout_id,
                        confirmed: true,
                        expected_cart_version: checkoutBanner.checkout.cart_version,
                        language_used: selectedLanguage,
                      })
                        .then((res) => {
                          if (res.cart) {
                            setLiveCartOverride((prev) => reconcileCartState(prev, res.cart ?? null));
                          }
                          setCheckoutBanner({ kind: "order_created", order: res.order });
                          onSyncShoppingState?.();
                          onNotify(res.message, "success");
                        })
                        .catch((err) =>
                          onNotify(
                            err instanceof Error ? err.message : "Confirmation failed",
                            "error",
                          ),
                        );
                    }}
                  >
                    Yes, Confirm Demo Order ({formatCurrency(checkoutBanner.checkout.total_amount)})
                  </button>
                  <button
                    type="button"
                    className="btn-secondary btn-sm"
                    onClick={() => {
                      void cancelShopCheckoutApi({
                        checkout_id: checkoutBanner.checkout.checkout_id,
                      }).then((res) => {
                        setLiveCartOverride((prev) => reconcileCartState(prev, res.cart));
                        setCheckoutBanner({ kind: "checkout_cancelled", cart: res.cart });
                        onSyncShoppingState?.();
                        onNotify("Checkout cancelled safely", "info");
                      });
                    }}
                  >
                    No, Cancel
                  </button>
                </div>
              </div>
            )}

          {checkoutBanner?.kind === "order_created" && (
            <div className="glass-inset checkout-receipt-banner">
              <CheckCircle2 size={22} className="text-green" />
              <div style={{ flex: 1 }}>
                <strong>Confirmed Demo Order: {checkoutBanner.order.order_code}</strong>
                <div className="mini-sub">
                  Total {formatCurrency(checkoutBanner.order.total_amount)} · Delivery{" "}
                  {checkoutBanner.order.estimated_delivery}
                </div>
              </div>
              <button
                type="button"
                className="btn-primary btn-sm"
                onClick={() => onTrackOrder?.(checkoutBanner.order.order_code)}
              >
                <Truck size={14} /> Track Order
              </button>
            </div>
          )}
        </section>
      )}

      {/* 4 Live Shopping & Cart Metrics */}
      <section className="saas-kpi-grid" aria-label="Live shopping metrics">
        <div className="glass-card kpi-tile kpi-tile--blue">
          <div className="kpi-tile__top">
            <span className="kpi-icon kpi-icon--blue">
              <ShoppingBag size={17} />
            </span>
            <span className="kpi-delta kpi-delta--neutral">Store Catalog</span>
          </div>
          <div className="kpi-tile__label">Available Products</div>
          <div className="kpi-tile__value">{catalogCount}</div>
        </div>

        <button
          type="button"
          className="glass-card kpi-tile kpi-tile--cyan kpi-tile--interactive"
          onClick={() => onNavigate?.("cart")}
        >
          <div className="kpi-tile__top">
            <span className="kpi-icon kpi-icon--cyan">
              <ShoppingCart size={17} />
            </span>
            <span className="kpi-delta kpi-delta--ok">Live Sync</span>
          </div>
          <div className="kpi-tile__label">Shopping Cart Items</div>
          <div className="kpi-tile__value">
            {effectiveCart?.item_count ?? 0} · {formatCurrency(effectiveCart?.total_amount ?? 0)}
          </div>
        </button>

        <button
          type="button"
          className="glass-card kpi-tile kpi-tile--purple kpi-tile--interactive"
          onClick={() => onNavigate?.("my_orders")}
        >
          <div className="kpi-tile__top">
            <span className="kpi-icon kpi-icon--purple">
              <PackageCheck size={17} />
            </span>
            <span className="kpi-delta kpi-delta--neutral">Demo Orders</span>
          </div>
          <div className="kpi-tile__label">Confirmed Demo Orders</div>
          <div className="kpi-tile__value">{demoOrdersCount}</div>
        </button>

        <div className="glass-card kpi-tile">
          <div className="kpi-tile__top">
            <span className="kpi-icon kpi-icon--cyan">
              <Globe size={17} />
            </span>
            <span className="kpi-delta kpi-delta--ok">5 Languages</span>
          </div>
          <div className="kpi-tile__label">Active Voice Language</div>
          <div className="kpi-tile__value">{selectedLanguage}</div>
        </div>
      </section>

      {/* Bottom Split: Quick Questions + Live Transcript */}
      <div className="grid-1-1">
        <section className="glass-card panel-card">
          <div className="panel-card__header">
            <div className="title-with-icon">
              <Zap size={16} className="text-purple" />
              <h3 className="panel-card__title">Quick Questions</h3>
            </div>
            <span className="panel-card__sub">Tap to ask via AI Voice</span>
          </div>

          <div className="quick-q-list">
            {QUICK_VOICE_QUESTIONS.map((q) => (
              <button
                key={q}
                type="button"
                className="quick-q-item"
                onClick={() => handleQuickQuestion(q)}
              >
                <span>{q}</span>
              </button>
            ))}
          </div>
        </section>

        <section className="glass-card panel-card">
          <div className="panel-card__header">
            <h3 className="panel-card__title">Live Transcript</h3>
            <div className="transcript-controls">
              <label className="switch-label">
                <span>Auto Scroll</span>
                <button
                  type="button"
                  role="switch"
                  aria-checked={autoScroll}
                  className={`toggle-switch${autoScroll ? " toggle-switch--on" : ""}`}
                  onClick={() => setAutoScroll((prev) => !prev)}
                >
                  <span className="toggle-switch__thumb" />
                </button>
              </label>

              <button
                type="button"
                className="icon-chip-btn"
                onClick={handleClearTranscript}
                disabled={transcript.length === 0 && toolActivities.length === 0}
                title="Clear transcript"
                aria-label="Clear transcript"
              >
                <Trash2 size={14} />
              </button>
            </div>
          </div>

          <div
            ref={transcriptBoxRef}
            className={`live-transcript-box${
              expandedTranscript ? " live-transcript-box--expanded" : ""
            }`}
            role="log"
            aria-live="polite"
          >
            {transcript.length === 0 ? (
              <p className="empty-hint">
                Conversation turns and live speech transcriptions appear here as you
                speak.
              </p>
            ) : (
              transcript.map((item) => (
                <div key={item.id} className="transcript-line">
                  <span className="transcript-line__time">{item.timestamp}</span>
                  <span
                    className={`transcript-dot ${
                      item.role === "user"
                        ? "transcript-dot--user"
                        : "transcript-dot--ai"
                    }`}
                  />
                  <p className="transcript-line__text">
                    <strong>{item.role === "user" ? "You:" : "AI_ShopNow:"}</strong>{" "}
                    {item.text}
                    {item.interrupted ? " (interrupted)" : ""}
                  </p>
                </div>
              ))
            )}
          </div>
        </section>
      </div>

      {/* Bottom Status & Selectors Bar */}
      <footer className="glass-card voice-bottom-bar">
        <div className="voice-bottom-bar__status">
          <span
            className={`status-dot-lg${
              status === "connected" ? " status-dot-lg--live" : ""
            }`}
          />
          <strong>{stageStatusText}</strong>
          <span className="hide-sm muted-text">
            {status === "connected"
              ? "Speak naturally — barge-in interruption supported"
              : "Supports English, Telugu, Hindi, Kannada & Tamil"}
          </span>
        </div>

        <div className="voice-bottom-bar__selectors">
          <label className="select-pill">
            <Globe size={14} />
            <select
              value={selectedLanguage}
              onChange={(e) => handleLanguageChange(e.target.value)}
              aria-label="Select conversation language"
            >
              {LANGUAGE_OPTIONS.map((lang) => (
                <option key={lang} value={lang}>
                  {lang}
                </option>
              ))}
            </select>
          </label>

          <label className="select-pill">
            <Volume2 size={14} />
            <select
              value={selectedVoice}
              onChange={(e) => handleVoiceChange(e.target.value)}
              aria-label="Select AI Voice"
            >
              {VOICE_OPTIONS.map((voice) => (
                <option key={voice} value={voice}>
                  Voice: {voice}
                </option>
              ))}
            </select>
          </label>
        </div>
      </footer>
    </div>
  );
}
