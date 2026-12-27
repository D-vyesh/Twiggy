import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ChevronDown,
  History,
  Loader2,
  MessageSquarePlus,
  Radio,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Trash2,
  Wand2,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useCart } from "../context/CartContext";
import {
  ApiClientError,
  deleteChatSessionRequest,
  fetchActivePreview,
  fetchChatHistory,
  fetchChatSessions,
  streamChatTurn,
} from "../lib/api";
import { firstName, formatINR, timeOfDayGreeting } from "../lib/format";
import { useVoice } from "../lib/useVoice";
import {
  allergenLabel,
  DIET_LABELS,
  type Cart,
  type ChatMessageItem,
  type ChatSessionSummary,
  type ChatTurnResult,
  type ContextualSuggestions,
  type HealthStatus,
  type Order,
  type OrderPreview,
  type ToolCallTrace,
  type UserPreferences,
} from "../lib/types";
import { Badge } from "../components/ui/Badge";
import { OrderTimelineCard } from "../orders/OrderTimeline";
import { Composer } from "./Composer";
import { MessageBubble } from "./MessageBubble";

function cartItemsSignature(
  restaurantId: string | null | undefined,
  items: ReadonlyArray<{ dish_id: string; quantity: number }>,
): string {
  if (!restaurantId || items.length === 0) return "";
  const sorted = [...items]
    .sort((a, b) => a.dish_id.localeCompare(b.dish_id))
    .map((i) => `${i.dish_id}x${i.quantity}`)
    .join(",");
  return `${restaurantId}:${sorted}`;
}

function hydrateSavedMessages(items: ChatMessageItem[]): ChatMessageItem[] {
  return items.map((msg) => {
    if (msg.role !== "assistant" || !msg.tool_calls?.length) {
      return msg;
    }
    let preview: OrderPreview | null = null;
    let order: Order | null = null;

    for (const tc of msg.tool_calls) {
      if (tc.is_error || !tc.result) continue;
      if (tc.tool_name === "preview_order" && "confirmation_id" in tc.result) {
        preview = tc.result as unknown as OrderPreview;
      } else if (tc.tool_name === "add_to_cart") {
        preview = null;
      } else if (
        (tc.tool_name === "place_order" ||
          tc.tool_name === "track_order" ||
          tc.tool_name === "cancel_order") &&
        "status" in tc.result
      ) {
        order = tc.result as unknown as Order;
        if (tc.tool_name === "place_order") {
          preview = null;
        }
      }
    }

    return { ...msg, preview, order };
  });
}

interface ChatPanelProps {
  health: HealthStatus | null;
  preferences: UserPreferences | null;
  contextSuggestions?: ContextualSuggestions | null;
  activeOrders?: Order[];
  allOrders?: Order[];
  queuedPrompt: { id: number; text: string } | null;
  onConsumeQueuedPrompt: () => void;
  onGoExplore: () => void;
  onOrderUpdated: (order: Order) => void;
  onCancelOrder: (orderId: string) => Promise<void>;
}

export function ChatPanel({
  health,
  preferences,
  contextSuggestions = null,
  activeOrders = [],
  allOrders = [],
  queuedPrompt,
  onConsumeQueuedPrompt,
  onGoExplore,
  onOrderUpdated,
  onCancelOrder,
}: ChatPanelProps) {
  const { user, token } = useAuth();
  const { cart, replaceFromServer } = useCart();

  const [sessionId, setSessionId] = useState<string | null>(null);
  const [sessions, setSessions] = useState<ChatSessionSummary[]>([]);
  const [sessionsOpen, setSessionsOpen] = useState(false);
  const [messages, setMessages] = useState<ChatMessageItem[]>([]);
  const [activePreview, setActivePreview] = useState<OrderPreview | null>(null);
  const [streaming, setStreaming] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [liveBannerExpanded, setLiveBannerExpanded] = useState(true);
  const [voiceDraft, setVoiceDraft] = useState<{ id: number; text: string } | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const scrollEndRef = useRef<HTMLDivElement>(null);
  const lastTurnWasVoiceRef = useRef(false);
  const sendMessageRef = useRef<(text: string, viaVoice?: boolean) => Promise<void>>(async () => {});
  const voiceSpeakRef = useRef<(text: string, messageId?: string) => void>(() => {});
  const voiceTtsEnabledRef = useRef(false);

  const voice = useVoice({
    onFinalTranscript: (transcript, shouldAutoSend) => {
      if (shouldAutoSend) {
        void sendMessageRef.current(transcript, true);
      } else {
        setVoiceDraft({ id: Date.now(), text: transcript });
      }
    },
  });

  useEffect(() => {
    voiceSpeakRef.current = voice.speak;
    voiceTtsEnabledRef.current = voice.ttsEnabled;
  }, [voice.speak, voice.ttsEnabled]);

  const refreshSessions = useCallback(async () => {
    if (!token) {
      setSessions([]);
      return;
    }
    try {
      setSessions(await fetchChatSessions(token));
    } catch {
      /* ignore */
    }
  }, [token]);

  useEffect(() => {
    abortRef.current?.abort();
    setSessionId(null);
    setMessages([]);
    setSessionsOpen(false);
    if (token) {
      void refreshSessions();
      fetchActivePreview(token)
        .then((p) => setActivePreview(p))
        .catch(() => setActivePreview(null));
    } else {
      setSessions([]);
      setActivePreview(null);
    }
  }, [user?.id, token, refreshSessions]);

  useEffect(() => {
    scrollEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, streaming]);

  // Keep activePreview synchronized when cart is mutated or cleared outside Genie chat (e.g. CartPanel sidebar)
  const cartSignature = cart ? cartItemsSignature(cart.restaurant_id, cart.items) : null;
  const previewSignature = activePreview
    ? cartItemsSignature(activePreview.restaurant_id, activePreview.items)
    : "";

  useEffect(() => {
    if (streaming || !token || cartSignature === null) return;
    if (cartSignature === "") {
      if (activePreview !== null) {
        setActivePreview(null);
      }
      return;
    }
    if (activePreview !== null && previewSignature !== cartSignature) {
      let cancelled = false;
      fetchActivePreview(token)
        .then((p) => {
          if (!cancelled) setActivePreview(p);
        })
        .catch(() => {
          if (!cancelled) setActivePreview(null);
        });
      return () => {
        cancelled = true;
      };
    }
  }, [streaming, token, cartSignature, previewSignature, activePreview]);

  const sendMessage = useCallback(
    async (rawText: string, viaVoice = false) => {
      const text = rawText.trim();
      if (!text || streaming || !token) return;

      lastTurnWasVoiceRef.current = viaVoice;
      voice.stopSpeaking();
      setSessionsOpen(false);

      const nowIso = new Date().toISOString();
      const tempUserId = `temp-user-${Date.now()}`;
      const tempAssistantId = `temp-assistant-${Date.now()}`;
      const currentSession = sessionId ?? "";

      const optimisticUser: ChatMessageItem = {
        id: tempUserId,
        session_id: currentSession,
        role: "user",
        content: text,
        tool_calls: [],
        created_at: nowIso,
      };
      const placeholderAssistant: ChatMessageItem = {
        id: tempAssistantId,
        session_id: currentSession,
        role: "assistant",
        content: "",
        tool_calls: [],
        created_at: nowIso,
        streaming: true,
      };

      setMessages((prev) => [...prev, optimisticUser, placeholderAssistant]);
      setStreaming(true);

      const controller = new AbortController();
      abortRef.current = controller;

      const updateAssistant = (updater: (m: ChatMessageItem) => ChatMessageItem) => {
        setMessages((prev) => prev.map((m) => (m.id === tempAssistantId ? updater(m) : m)));
      };

      try {
        await streamChatTurn(
          token,
          { message: text, session_id: sessionId },
          (eventName, payload) => {
            if (!payload || typeof payload !== "object") return;
            const data = payload as Record<string, unknown>;

            if (eventName === "session") {
              const sid = typeof data.session_id === "string" ? data.session_id : null;
              if (sid) setSessionId(sid);
              return;
            }

            if (eventName === "tool_call_start") {
              const newTrace: ToolCallTrace = {
                call_id: String(data.call_id ?? `call_${Date.now()}`),
                step: Number(data.step ?? 1),
                tool_name: String(data.tool_name ?? "tool"),
                arguments:
                  data.arguments && typeof data.arguments === "object"
                    ? (data.arguments as Record<string, unknown>)
                    : {},
                is_error: false,
                duration_ms: 0,
                summary: "Calling /mcp tool…",
                running: true,
              };
              updateAssistant((m) => ({
                ...m,
                tool_calls: [...m.tool_calls, newTrace],
              }));
              return;
            }

            if (eventName === "tool_call_result") {
              const doneTrace = payload as ToolCallTrace;
              updateAssistant((m) => {
                const exists = m.tool_calls.some((t) => t.call_id === doneTrace.call_id);
                const nextCalls = exists
                  ? m.tool_calls.map((t) =>
                      t.call_id === doneTrace.call_id ? { ...doneTrace, running: false } : t
                    )
                  : [...m.tool_calls, { ...doneTrace, running: false }];
                return { ...m, tool_calls: nextCalls };
              });
              return;
            }

            if (eventName === "cart_updated") {
              replaceFromServer(payload as Cart);
              return;
            }

            if (eventName === "preview_ready") {
              const preview = payload as OrderPreview;
              setActivePreview(preview);
              updateAssistant((m) => ({ ...m, preview }));
              return;
            }

            if (eventName === "order_updated") {
              const ord = payload as Order;
              setActivePreview(null);
              onOrderUpdated(ord);
              updateAssistant((m) => ({ ...m, order: ord, preview: null }));
              return;
            }

            if (eventName === "token") {
              const delta = typeof data.delta === "string" ? data.delta : "";
              if (delta) {
                updateAssistant((m) => ({ ...m, content: m.content + delta }));
              }
              return;
            }

            if (eventName === "done") {
              const turn = payload as ChatTurnResult;
              setSessionId(turn.session_id);
              replaceFromServer(turn.cart);
              setActivePreview(turn.active_preview);
              if (turn.latest_order) {
                onOrderUpdated(turn.latest_order);
              }
              if (turn.reply && (voiceTtsEnabledRef.current || lastTurnWasVoiceRef.current)) {
                voiceSpeakRef.current(turn.reply, turn.assistant_message_id);
              }
              setMessages((prev) =>
                prev.map((m) => {
                  if (m.id === tempUserId) {
                    return { ...m, id: turn.user_message_id, session_id: turn.session_id };
                  }
                  if (m.id === tempAssistantId) {
                    return {
                      ...m,
                      id: turn.assistant_message_id,
                      session_id: turn.session_id,
                      content: turn.reply || m.content,
                      tool_calls: turn.tool_calls.map((t) => ({ ...t, running: false })),
                      preview: turn.active_preview ?? m.preview ?? null,
                      order: m.order ?? null,
                      latency_ms: turn.latency_ms,
                      streaming: false,
                    };
                  }
                  return m;
                })
              );
              return;
            }

            if (eventName === "error") {
              const detail =
                typeof data.detail === "string"
                  ? data.detail
                  : "Genie encountered an error while processing your request.";
              updateAssistant((m) => ({
                ...m,
                content: m.content || detail,
                tone: "error",
                streaming: false,
              }));
            }
          },
          controller.signal
        );
        void refreshSessions();
      } catch (err: unknown) {
        if (controller.signal.aborted) {
          updateAssistant((m) => ({
            ...m,
            content: m.content || "Stopped response stream.",
            streaming: false,
          }));
        } else if (err instanceof ApiClientError && (err.status === 404 || err.status === 405)) {
          updateAssistant((m) => ({
            ...m,
            tone: "notice",
            streaming: false,
            content:
              "Genie's `/api/chat/stream` endpoint wasn't found on this server. You can browse restaurants, filter by guardrails, and place real orders in Explore right now!",
          }));
        } else {
          const msg = err instanceof Error ? err.message : "Chat request failed";
          updateAssistant((m) => ({
            ...m,
            content: m.content || msg,
            tone: "error",
            streaming: false,
          }));
        }
      } finally {
        abortRef.current = null;
        setStreaming(false);
      }
    },
    [streaming, token, sessionId, replaceFromServer, onOrderUpdated, refreshSessions, voice.stopSpeaking]
  );

  useEffect(() => {
    sendMessageRef.current = sendMessage;
  }, [sendMessage]);

  // Execute external prompts triggered from sidebar (e.g. Reorder / Usual)
  useEffect(() => {
    if (!queuedPrompt || streaming) return;
    const text = queuedPrompt.text;
    onConsumeQueuedPrompt();
    void sendMessage(text);
  }, [queuedPrompt, streaming, onConsumeQueuedPrompt, sendMessage]);

  const handleSelectSession = async (targetId: string) => {
    if (!token || streaming) return;
    setLoadingHistory(true);
    setSessionsOpen(false);
    try {
      const [history, freshPreview] = await Promise.all([
        fetchChatHistory(token, targetId),
        fetchActivePreview(token).catch(() => null),
      ]);
      setSessionId(targetId);
      setMessages(hydrateSavedMessages(history));
      setActivePreview(freshPreview);
    } catch {
      /* ignore */
    } finally {
      setLoadingHistory(false);
    }
  };

  const handleDeleteSession = async (targetId: string) => {
    if (!token || streaming) return;
    try {
      await deleteChatSessionRequest(token, targetId);
      if (sessionId === targetId) {
        setSessionId(null);
        setMessages([]);
      }
      await refreshSessions();
    } catch {
      /* ignore */
    }
  };

  const handleNewChat = () => {
    if (streaming) abortRef.current?.abort();
    voice.stopListening();
    voice.stopSpeaking();
    setSessionId(null);
    setMessages([]);
    setSessionsOpen(false);
  };

  const safeUsual = preferences?.usual_dishes.find(
    (d) =>
      d.safe_for_user &&
      d.restaurant_is_open &&
      (!user || d.restaurant_city.toLowerCase() === user.city.toLowerCase())
  );

  // Pin newest active order into Chat via SSE if it isn't already rendered inside this chat thread (G3)
  const pinnedActiveOrder = activeOrders.find(
    (ord) => !messages.some((m) => m.order?.id === ord.id)
  );

  const starterPrompts = [
    ...(safeUsual
      ? [
          {
            badge: "Your Usual",
            text: `Order my usual ${safeUsual.dish_name} from ${safeUsual.restaurant_name}`,
          },
        ]
      : []),
    ...(contextSuggestions?.suggested_prompts?.[0]
      ? [
          {
            badge: `${Math.round(contextSuggestions.weather.temperature_c)}°C · ${contextSuggestions.meal_slot_label}`,
            text: contextSuggestions.suggested_prompts[0],
          },
        ]
      : []),
    {
      badge: "Multi-constraint",
      text:
        user?.diet === "jain"
          ? "Get me a light Jain lunch under ₹300 that arrives in 30 minutes"
          : "Order something spicy under ₹300 that arrives in 30 minutes",
    },
    {
      badge: "Hinglish",
      text:
        user?.diet === "jain"
          ? "Kuch halka Jain khana ₹300 ke andar jo 30 min mein aa jaye"
          : "Kuch teekha ₹300 ke andar jo 30 min mein aa jaye",
    },
    {
      badge: "Clarifying question",
      text: "Something nice for dinner",
    },
    {
      badge: "Top rated",
      text: "Show top-rated South Indian restaurants open right now",
    },
    {
      badge: "High-value >₹2,000",
      text: "Order 10 paneer biryanis for the office",
    },
  ];

  return (
    <section className="card relative flex min-h-[calc(100vh-11rem)] flex-col overflow-hidden">
      {/* Header */}
      <div className="relative flex flex-wrap items-center justify-between gap-2 border-b border-stone-100 px-5 py-3.5 dark:border-white/[0.06]">
        <div className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-gradient text-white shadow-sm">
            <Sparkles className="h-4 w-4" />
          </span>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-sm font-extrabold text-stone-900 dark:text-white">Genie Assistant</h1>
              <Badge tone="brand">8 MCP Tools · SSE · Voice</Badge>
            </div>
            <p className="text-[11px] text-stone-500 dark:text-stone-400">
              Streaming replies, visible `/mcp` tool traces &amp; code guardrails
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          {sessions.length > 0 && (
            <button
              type="button"
              onClick={() => setSessionsOpen((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-stone-200/80 bg-white px-2.5 py-1.5 text-xs font-semibold text-stone-700 transition hover:border-brand-300 hover:bg-brand-50/40 dark:border-white/10 dark:bg-white/[0.04] dark:text-stone-200"
            >
              <History className="h-3.5 w-3.5 text-stone-400" />
              History ({sessions.length})
            </button>
          )}
          {messages.length > 0 && (
            <button
              type="button"
              onClick={handleNewChat}
              className="inline-flex items-center gap-1.5 rounded-xl bg-stone-100 px-2.5 py-1.5 text-xs font-semibold text-stone-700 transition hover:bg-stone-200/70 dark:bg-white/[0.06] dark:text-stone-200 dark:hover:bg-white/10"
            >
              <MessageSquarePlus className="h-3.5 w-3.5 text-brand-500" /> New chat
            </button>
          )}
        </div>

        {/* Saved conversations dropdown */}
        {sessionsOpen && sessions.length > 0 && (
          <div className="card absolute right-4 top-15 z-30 w-80 overflow-hidden rounded-2xl shadow-2xl">
            <div className="border-b border-stone-100 bg-stone-50/80 px-3.5 py-2 text-[10.5px] font-bold uppercase tracking-wider text-stone-400 dark:border-white/[0.06] dark:bg-white/[0.03]">
              Saved conversations
            </div>
            <div className="max-h-64 divide-y divide-stone-100 overflow-y-auto dark:divide-white/[0.06]">
              {sessions.map((s) => (
                <div
                  key={s.session_id}
                  className={`flex items-center justify-between gap-2 px-3.5 py-2.5 text-xs transition ${
                    s.session_id === sessionId
                      ? "bg-brand-50/70 dark:bg-brand-500/10"
                      : "hover:bg-stone-50 dark:hover:bg-white/[0.04]"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => void handleSelectSession(s.session_id)}
                    className="min-w-0 flex-1 text-left"
                  >
                    <div className="truncate font-semibold text-stone-900 dark:text-white">{s.title}</div>
                    <div className="text-[11px] text-stone-400">{s.message_count} messages</div>
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDeleteSession(s.session_id)}
                    aria-label="Delete conversation"
                    className="rounded-lg p-1 text-stone-400 hover:bg-red-50 hover:text-red-600 dark:hover:bg-red-500/15 dark:hover:text-red-300"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {health && health.llm_configured === false && (
        <div className="mx-5 mt-3.5 flex items-center gap-2 rounded-2xl border border-amber-200 bg-amber-50/90 px-3.5 py-2.5 text-xs text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
          <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400" />
          <span>
            <code className="rounded bg-white px-1.5 py-0.5 font-mono text-[11px] dark:bg-white/10">
              LLM_API_KEY
            </code>{" "}
            is not configured on the backend yet. Add your key in{" "}
            <code className="rounded bg-white px-1.5 py-0.5 font-mono text-[11px] dark:bg-white/10">.env</code>{" "}
            to run live LLM turns, or order right now in <strong>Explore</strong>.
          </span>
        </div>
      )}

      {pinnedActiveOrder && (
        <div className="border-b border-brand-100 bg-brand-50/45 px-4 py-2.5 sm:px-5 dark:border-brand-500/15 dark:bg-brand-500/[0.06]">
          <button
            type="button"
            onClick={() => setLiveBannerExpanded((v) => !v)}
            className="flex w-full items-center justify-between gap-2 text-left text-xs font-bold text-brand-800 dark:text-brand-200"
          >
            <span className="inline-flex items-center gap-2">
              <Radio className="h-3.5 w-3.5 animate-pulse text-emerald-500" />
              Live order tracking pushed to chat · {pinnedActiveOrder.restaurant_name}
            </span>
            <ChevronDown
              className={`h-3.5 w-3.5 transition-transform ${liveBannerExpanded ? "rotate-180" : ""}`}
            />
          </button>
          {liveBannerExpanded && (
            <div className="mt-2.5">
              <OrderTimelineCard
                order={pinnedActiveOrder}
                compact
                onCancel={onCancelOrder}
                onLiveUpdate={onOrderUpdated}
                onReorderInGenie={(p) => void sendMessage(p)}
              />
            </div>
          )}
        </div>
      )}

      {/* Body */}
      <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-6">
        {loadingHistory ? (
          <div className="flex h-44 items-center justify-center gap-2 text-xs font-medium text-stone-500">
            <Loader2 className="h-4 w-4 animate-spin text-brand-500" />
            Loading conversation…
          </div>
        ) : messages.length === 0 ? (
          <div className="mx-auto flex h-full max-w-xl flex-col justify-center py-4">
            <div className="inline-flex w-fit items-center gap-1.5 rounded-full bg-brand-50 px-3 py-1 text-xs font-bold text-brand-700 dark:bg-brand-500/10 dark:text-brand-300">
              <Wand2 className="h-3.5 w-3.5" /> Powered by Twiggy Remote MCP
            </div>
            <h2 className="mt-3 text-2xl font-extrabold text-stone-900 sm:text-3xl dark:text-white">
              {timeOfDayGreeting()},{" "}
              <span className="text-brand-gradient">{user ? firstName(user.name) : "there"}</span>!
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-stone-600 dark:text-stone-300">
              Tell me what you're craving, tweak quantities in follow-up messages (<em>“make it two”</em>,{" "}
              <em>“less spicy”</em>), and I'll always preview your cart before placing anything.
            </p>

            {safeUsual && (
              <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-brand-200/80 bg-brand-50/60 px-4 py-3 text-xs dark:border-brand-500/25 dark:bg-brand-500/10">
                <div className="min-w-0">
                  <div className="inline-flex items-center gap-1.5 font-bold text-brand-700 dark:text-brand-300">
                    <RotateCcw className="h-3.5 w-3.5" />
                    Welcome back! Want your usual from {safeUsual.restaurant_name}?
                  </div>
                  <p className="mt-0.5 text-stone-600 dark:text-stone-300">
                    <strong>{safeUsual.dish_name}</strong> ({formatINR(safeUsual.unit_price)}) · ordered{" "}
                    {safeUsual.order_count}× · verified safe for your profile
                  </p>
                </div>
                <button
                  type="button"
                  disabled={streaming}
                  onClick={() =>
                    void sendMessage(
                      `Order my usual ${safeUsual.dish_name} from ${safeUsual.restaurant_name}`
                    )
                  }
                  className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-brand-gradient px-3.5 py-2 text-xs font-bold text-white shadow-xs transition hover:brightness-105 disabled:opacity-50"
                >
                  <RotateCcw className="h-3.5 w-3.5" /> Order my usual
                </button>
              </div>
            )}

            {user && (
              <div className="mt-4 flex flex-wrap items-center gap-1.5 rounded-2xl border border-emerald-200/70 bg-emerald-50/60 px-3.5 py-2.5 text-xs dark:border-emerald-500/20 dark:bg-emerald-500/[0.07]">
                <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
                <span className="font-semibold text-emerald-900 dark:text-emerald-200">Active guardrails:</span>
                <Badge tone="success">{DIET_LABELS[user.diet]}</Badge>
                <Badge tone="neutral">{formatINR(user.default_budget)} budget</Badge>
                <Badge tone="neutral">{user.city}</Badge>
                {user.allergens.map((a) => (
                  <Badge key={a} tone="danger">
                    No {allergenLabel(a).toLowerCase()}
                  </Badge>
                ))}
              </div>
            )}

            <div className="mt-6">
              <p className="mb-2.5 text-[11px] font-bold uppercase tracking-[0.14em] text-stone-400">
                Try a quick prompt
              </p>
              <div className="grid gap-2.5 sm:grid-cols-2">
                {starterPrompts.map((item) => (
                  <button
                    key={item.text}
                    type="button"
                    disabled={streaming}
                    onClick={() => void sendMessage(item.text)}
                    className="group flex flex-col items-start rounded-2xl border border-stone-200/80 bg-cream/50 p-3.5 text-left transition-all hover:-translate-y-0.5 hover:border-brand-300 hover:bg-white hover:shadow-sm disabled:opacity-50 dark:border-white/10 dark:bg-white/[0.03] dark:hover:border-brand-500/40 dark:hover:bg-white/[0.06]"
                  >
                    <span className="inline-flex items-center gap-1 rounded-full bg-white px-2 py-0.5 text-[10px] font-bold text-brand-700 ring-1 ring-stone-200/70 dark:bg-white/10 dark:text-brand-300 dark:ring-white/10">
                      {item.badge === "Your Usual" && <RotateCcw className="h-2.5 w-2.5" />}
                      {item.badge}
                    </span>
                    <span className="mt-1.5 text-xs font-semibold text-stone-700 group-hover:text-stone-950 dark:text-stone-200 dark:group-hover:text-white">
                      “{item.text}”
                    </span>
                  </button>
                ))}
              </div>
            </div>
          </div>
        ) : (
          <div className="space-y-5">
            {(() => {
              const ordersById = new Map(
                (allOrders.length > 0 ? allOrders : activeOrders).map((o) => [o.id, o])
              );
              const latestActivePreviewMsgId = activePreview?.confirmation_id
                ? ([...messages]
                    .reverse()
                    .find((msg) => msg.preview?.confirmation_id === activePreview.confirmation_id)
                    ?.id ?? null)
                : null;
              return messages.map((m) => {
                const syncedOrder = m.order ? (ordersById.get(m.order.id) ?? m.order) : null;
                const displayMsg = syncedOrder && syncedOrder !== m.order ? { ...m, order: syncedOrder } : m;
                return (
                  <MessageBubble
                    key={m.id}
                    message={displayMsg}
                    userName={user?.name ?? "You"}
                    activeConfirmationId={
                      m.id === latestActivePreviewMsgId ? activePreview?.confirmation_id : null
                    }
                    streaming={streaming}
                    ttsSupported={voice.ttsSupported}
                    isSpeaking={voice.speaking && voice.speakingMessageId === m.id}
                    onSpeak={(replyText, msgId) => voice.speak(replyText, msgId)}
                    onStopSpeaking={voice.stopSpeaking}
                    onQuickPrompt={(p) => void sendMessage(p)}
                    onOrderUpdated={onOrderUpdated}
                    onCancelOrder={onCancelOrder}
                    onExplore={onGoExplore}
                  />
                );
              });
            })()}
            <div ref={scrollEndRef} />
          </div>
        )}
      </div>

      {/* Composer */}
      <div className="border-t border-stone-100 bg-stone-50/60 p-3.5 sm:p-4 dark:border-white/[0.06] dark:bg-white/[0.02]">
        <Composer
          onSend={(t) => void sendMessage(t, false)}
          onStop={() => abortRef.current?.abort()}
          streaming={streaming}
          draftAppend={voiceDraft}
          onConsumeDraftAppend={() => setVoiceDraft(null)}
          sttSupported={voice.sttSupported}
          ttsSupported={voice.ttsSupported}
          listening={voice.listening}
          interimTranscript={voice.interimTranscript}
          voiceError={voice.voiceError}
          onClearVoiceError={voice.clearVoiceError}
          voiceLang={voice.voiceLang}
          onVoiceLangChange={voice.setVoiceLang}
          autoSendVoice={voice.autoSendVoice}
          onToggleAutoSendVoice={() => voice.setAutoSendVoice(!voice.autoSendVoice)}
          ttsEnabled={voice.ttsEnabled}
          onToggleTts={() => voice.setTtsEnabled(!voice.ttsEnabled)}
          speaking={voice.speaking}
          onStopSpeaking={voice.stopSpeaking}
          onToggleListening={voice.toggleListening}
        />
      </div>
    </section>
  );
}
