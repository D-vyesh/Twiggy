import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
} from "react";
import {
  AlertTriangle,
  Bot,
  History,
  Loader2,
  LogIn,
  MessageSquarePlus,
  RotateCcw,
  Send,
  ShieldCheck,
  Sparkles,
  Square,
  Trash2,
  User,
} from "lucide-react";
import {
  deleteChatSessionRequest,
  fetchChatHistory,
  fetchChatSessions,
  streamChatTurn,
} from "../lib/api";
import type {
  Cart,
  ChatMessageItem,
  ChatSessionSummary,
  ChatTurnResult,
  HealthStatus,
  Order,
  OrderPreview,
  ToolCallTrace,
  UserPreferences,
  UserProfile,
} from "../lib/types";
import { FormattedMessage } from "./FormattedMessage";
import { LiveOrderTracker } from "./LiveOrderTracker";
import { OrderPreviewCard } from "./OrderPreviewCard";
import { ToolTraceList } from "./ToolTraceList";

interface ChatWorkspaceProps {
  token: string | null;
  user: UserProfile | null;
  health: HealthStatus | null;
  activePreview: OrderPreview | null;
  preferences: UserPreferences | null;
  queuedPrompt: { id: number; text: string } | null;
  onConsumeQueuedPrompt: () => void;
  onOpenAuth: () => void;
  onCartChange: (cart: Cart) => void;
  onPreviewChange: (preview: OrderPreview | null) => void;
  onOrderChange: (order: Order) => void;
  onStreamingChange: (streaming: boolean) => void;
}

const MCP_TOOLS = [
  "search_restaurants",
  "get_menu",
  "add_to_cart",
  "view_cart",
  "preview_order",
  "place_order",
  "track_order",
  "cancel_order",
];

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

    return {
      ...msg,
      preview,
      order,
    };
  });
}

export function ChatWorkspace({
  token,
  user,
  health,
  activePreview,
  preferences,
  queuedPrompt,
  onConsumeQueuedPrompt,
  onOpenAuth,
  onCartChange,
  onPreviewChange,
  onOrderChange,
  onStreamingChange,
}: ChatWorkspaceProps) {
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [sessions, setSessions] = useState<ChatSessionSummary[]>([]);
  const [sessionsOpen, setSessionsOpen] = useState(false);
  const [messages, setMessages] = useState<ChatMessageItem[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const setStreamingState = useCallback(
    (value: boolean) => {
      setStreaming(value);
      onStreamingChange(value);
    },
    [onStreamingChange]
  );

  const refreshSessions = useCallback(async () => {
    if (!token) {
      setSessions([]);
      return;
    }
    try {
      const list = await fetchChatSessions(token);
      setSessions(list);
    } catch {
      // Ignore background session list errors
    }
  }, [token]);

  // Reset conversation workspace when user identity changes
  useEffect(() => {
    abortRef.current?.abort();
    setSessionId(null);
    setMessages([]);
    setErrorBanner(null);
    setSessionsOpen(false);
    if (token) {
      void refreshSessions();
    } else {
      setSessions([]);
    }
  }, [user?.id, token, refreshSessions]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const sendMessage = useCallback(
    async (rawText: string) => {
      const text = rawText.trim();
      if (!text || streaming) return;
      if (!token || !user) {
        onOpenAuth();
        return;
      }

      setErrorBanner(null);
      setInput("");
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
      setStreamingState(true);

      const controller = new AbortController();
      abortRef.current = controller;

      const updateAssistant = (
        updater: (prevMsg: ChatMessageItem) => ChatMessageItem
      ) => {
        setMessages((prev) =>
          prev.map((m) => (m.id === tempAssistantId ? updater(m) : m))
        );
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
              if (sid) {
                setSessionId(sid);
              }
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
                summary: "Calling /mcp tool...",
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
                      t.call_id === doneTrace.call_id
                        ? { ...doneTrace, running: false }
                        : t
                    )
                  : [...m.tool_calls, { ...doneTrace, running: false }];
                return { ...m, tool_calls: nextCalls };
              });
              return;
            }

            if (eventName === "cart_updated") {
              onCartChange(payload as Cart);
              return;
            }

            if (eventName === "preview_ready") {
              const preview = payload as OrderPreview;
              onPreviewChange(preview);
              updateAssistant((m) => ({ ...m, preview }));
              return;
            }

            if (eventName === "order_updated") {
              const ord = payload as Order;
              onOrderChange(ord);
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
              onCartChange(turn.cart);
              onPreviewChange(turn.active_preview);
              if (turn.latest_order) {
                onOrderChange(turn.latest_order);
              }
              setMessages((prev) =>
                prev.map((m) => {
                  if (m.id === tempUserId) {
                    return {
                      ...m,
                      id: turn.user_message_id,
                      session_id: turn.session_id,
                    };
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
              setErrorBanner(detail);
              updateAssistant((m) => ({
                ...m,
                content: m.content || detail,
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
        } else {
          const msg = err instanceof Error ? err.message : "Chat request failed";
          setErrorBanner(msg);
          updateAssistant((m) => ({
            ...m,
            content: m.content || msg,
            streaming: false,
          }));
        }
      } finally {
        abortRef.current = null;
        setStreamingState(false);
      }
    },
    [
      streaming,
      token,
      user,
      sessionId,
      onOpenAuth,
      setStreamingState,
      onCartChange,
      onPreviewChange,
      onOrderChange,
      refreshSessions,
    ]
  );

  // Execute external prompts triggered from CartSidebar (e.g. Preview / Confirm / Reorder)
  useEffect(() => {
    if (!queuedPrompt || streaming) return;
    const promptText = queuedPrompt.text;
    onConsumeQueuedPrompt();
    void sendMessage(promptText);
  }, [queuedPrompt, streaming, onConsumeQueuedPrompt, sendMessage]);

  const handleSelectSession = async (targetSessionId: string) => {
    if (!token || streaming) return;
    setLoadingHistory(true);
    setSessionsOpen(false);
    setErrorBanner(null);
    try {
      const history = await fetchChatHistory(token, targetSessionId);
      setSessionId(targetSessionId);
      setMessages(hydrateSavedMessages(history));
    } catch (err: unknown) {
      setErrorBanner(err instanceof Error ? err.message : "Could not load chat session");
    } finally {
      setLoadingHistory(false);
    }
  };

  const handleDeleteSession = async (targetSessionId: string) => {
    if (!token || streaming) return;
    try {
      await deleteChatSessionRequest(token, targetSessionId);
      if (sessionId === targetSessionId) {
        setSessionId(null);
        setMessages([]);
      }
      await refreshSessions();
    } catch (err: unknown) {
      setErrorBanner(err instanceof Error ? err.message : "Could not delete session");
    }
  };

  const handleNewChat = () => {
    if (streaming) {
      abortRef.current?.abort();
    }
    setSessionId(null);
    setMessages([]);
    setErrorBanner(null);
    setSessionsOpen(false);
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void sendMessage(input);
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void sendMessage(input);
    }
  };

  const safeUsual = preferences?.usual_dishes.find(
    (d) =>
      d.safe_for_user &&
      d.restaurant_is_open &&
      (!user || d.restaurant_city.toLowerCase() === user.city.toLowerCase())
  );

  const starterPrompts = [
    ...(safeUsual
      ? [
          {
            badge: "Your Usual (G2)",
            text: `Order my usual ${safeUsual.dish_name} from ${safeUsual.restaurant_name}`,
          },
        ]
      : []),
    {
      badge: "Multi-Constraint",
      text:
        user?.diet === "jain"
          ? "Get me a light Jain lunch under ₹300 that arrives in 30 minutes"
          : "Order something spicy under ₹300 that arrives in 30 minutes",
    },
    {
      badge: "Clarifying Q",
      text: "Something nice",
    },
    {
      badge: "High-Value >₹2,000",
      text: "Order 10 paneer biryanis for the office",
    },
  ];

  return (
    <section className="flex min-h-[640px] flex-col rounded-2xl border border-stone-200 bg-white shadow-sm lg:col-span-8 lg:h-[calc(100vh-7.5rem)]">
      {/* Header */}
      <div className="relative flex flex-wrap items-center justify-between gap-2 border-b border-stone-100 px-5 py-3.5">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-orange-600" />
          <h2 className="text-sm font-semibold text-stone-900">Genie Chat Workspace</h2>
          <span className="rounded-md bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-800">
            8 Tools via /mcp
          </span>
        </div>

        <div className="flex items-center gap-2">
          {user && sessions.length > 0 && (
            <button
              type="button"
              onClick={() => setSessionsOpen((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-stone-200 bg-white px-2.5 py-1.5 text-xs font-medium text-stone-700 hover:bg-stone-50"
            >
              <History className="h-3.5 w-3.5 text-stone-500" />
              <span>History ({sessions.length})</span>
            </button>
          )}

          {user && (
            <button
              type="button"
              onClick={handleNewChat}
              className="inline-flex items-center gap-1.5 rounded-xl border border-stone-200 bg-stone-50 px-2.5 py-1.5 text-xs font-semibold text-stone-800 hover:bg-stone-100"
            >
              <MessageSquarePlus className="h-3.5 w-3.5 text-orange-600" />
              New Chat
            </button>
          )}
        </div>

        {sessionsOpen && sessions.length > 0 && (
          <div className="absolute right-5 top-13 z-20 w-80 overflow-hidden rounded-2xl border border-stone-200 bg-white shadow-xl">
            <div className="border-b border-stone-100 bg-stone-50 px-3.5 py-2 text-[11px] font-semibold uppercase tracking-wide text-stone-500">
              Saved Conversations
            </div>
            <div className="max-h-64 divide-y divide-stone-100 overflow-y-auto">
              {sessions.map((s) => (
                <div
                  key={s.session_id}
                  className={`flex items-center justify-between gap-2 px-3.5 py-2.5 text-xs ${
                    s.session_id === sessionId ? "bg-orange-50/70" : "hover:bg-stone-50"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => void handleSelectSession(s.session_id)}
                    className="min-w-0 flex-1 text-left"
                  >
                    <div className="truncate font-medium text-stone-900">{s.title}</div>
                    <div className="text-[11px] text-stone-400">
                      {s.message_count} messages
                    </div>
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDeleteSession(s.session_id)}
                    className="rounded p-1 text-stone-400 hover:bg-red-50 hover:text-red-600"
                    aria-label="Delete session"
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
        <div className="mx-5 mt-3 flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2 text-xs text-amber-900">
          <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
          <span>
            <code className="rounded bg-white px-1 py-0.5 font-mono text-[11px]">
              LLM_API_KEY
            </code>{" "}
            is not set on the backend yet. Add your Gemini, Groq, or OpenRouter key in{" "}
            <code className="rounded bg-white px-1 py-0.5 font-mono text-[11px]">.env</code>{" "}
            to run live Genie turns.
          </span>
        </div>
      )}

      {errorBanner && (
        <div className="mx-5 mt-3 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2 text-xs font-medium text-red-800">
          {errorBanner}
        </div>
      )}

      {/* Messages Viewport */}
      <div className="flex-1 space-y-4 overflow-y-auto p-5">
        {loadingHistory ? (
          <div className="flex h-40 items-center justify-center gap-2 text-xs text-stone-500">
            <Loader2 className="h-4 w-4 animate-spin text-orange-600" />
            Loading conversation...
          </div>
        ) : messages.length === 0 ? (
          <div className="space-y-5">
            <div className="flex items-start gap-3">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-orange-100 text-orange-700">
                <Bot className="h-4 w-4" />
              </div>
              <div className="max-w-2xl rounded-2xl rounded-tl-sm bg-stone-100 px-4 py-3 text-sm text-stone-800">
                <p className="font-semibold text-stone-950">
                  {user
                    ? `Hi ${user.name}! Ready to order safely in ${user.city}.`
                    : "Welcome to Twiggy Genie — sign in to order with code-level diet & allergen guardrails."}
                </p>
                <p className="mt-1 text-stone-600">
                  I search open restaurants, respect your{" "}
                  {user ? (
                    <>
                      <strong className="uppercase">{user.diet}</strong> diet
                      {user.allergens.length > 0
                        ? ` and block [${user.allergens.join(", ")}]`
                        : ""}
                    </>
                  ) : (
                    "diet & allergen profile"
                  )}
                  , handle multi-turn edits (<em>&ldquo;make it two&rdquo;</em>,{" "}
                  <em>&ldquo;less spicy&rdquo;</em>), and always show an itemized order preview
                  before placing anything.
                </p>
              </div>
            </div>

            {user ? (
              <div className="space-y-2">
                <div className="text-xs font-semibold uppercase tracking-wide text-stone-400">
                  Try a Quick Prompt
                </div>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {starterPrompts.map((item) => (
                    <button
                      key={item.text}
                      type="button"
                      disabled={streaming}
                      onClick={() => void sendMessage(item.text)}
                      className="group flex flex-col items-start rounded-xl border border-stone-200 bg-stone-50/70 p-3 text-left transition hover:border-orange-300 hover:bg-orange-50/50"
                    >
                      <span className="inline-flex items-center gap-1 rounded-md bg-white px-2 py-0.5 text-[10px] font-semibold text-orange-700 shadow-2xs">
                        {item.badge.includes("Usual") && <RotateCcw className="h-2.5 w-2.5" />}
                        {item.badge}
                      </span>
                      <span className="mt-1.5 text-xs font-medium text-stone-800 group-hover:text-stone-950">
                        &ldquo;{item.text}&rdquo;
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <div className="rounded-xl border border-orange-200 bg-orange-50/60 p-4">
                <p className="text-xs text-orange-950">
                  Sign in with one of the 1-click seeded demo accounts (Veg w/ Peanut allergy
                  or Non-Veg) or create your own profile to start chatting with Genie.
                </p>
                <button
                  type="button"
                  onClick={onOpenAuth}
                  className="mt-3 inline-flex items-center gap-1.5 rounded-xl bg-orange-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-orange-700"
                >
                  <LogIn className="h-3.5 w-3.5" />
                  Sign In / Demo Accounts
                </button>
              </div>
            )}

            <div className="rounded-xl border border-stone-200 bg-stone-50/80 p-3.5">
              <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-wide text-stone-500">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                Same 8 Contract MCP Tools &amp; Deterministic Guardrails
              </div>
              <div className="mt-2.5 flex flex-wrap gap-1.5">
                {MCP_TOOLS.map((tool) => (
                  <code
                    key={tool}
                    className="rounded-md border border-stone-200 bg-white px-2 py-0.5 text-[11px] font-medium text-stone-700"
                  >
                    {tool}
                  </code>
                ))}
              </div>
            </div>
          </div>
        ) : (
          messages.map((msg) =>
            msg.role === "user" ? (
              <div key={msg.id} className="flex justify-end">
                <div className="flex max-w-[82%] items-start gap-2.5">
                  <div className="rounded-2xl rounded-tr-sm bg-orange-600 px-4 py-2.5 text-sm text-white shadow-2xs">
                    <p className="whitespace-pre-wrap">{msg.content}</p>
                  </div>
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-stone-200 text-stone-700">
                    <User className="h-4 w-4" />
                  </div>
                </div>
              </div>
            ) : (
              <div key={msg.id} className="flex items-start gap-3">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-orange-100 text-orange-700">
                  <Bot className="h-4 w-4" />
                </div>
                <div className="min-w-0 max-w-[88%] flex-1">
                  <ToolTraceList traces={msg.tool_calls} />

                  <div className="rounded-2xl rounded-tl-sm bg-stone-100 px-4 py-3 text-stone-800">
                    {msg.content ? (
                      <FormattedMessage content={msg.content} />
                    ) : msg.streaming ? (
                      <div className="flex items-center gap-2 text-xs text-stone-500">
                        <Loader2 className="h-3.5 w-3.5 animate-spin text-orange-600" />
                        <span>Genie is thinking...</span>
                      </div>
                    ) : null}

                    {msg.latency_ms && !msg.streaming && (
                      <div className="mt-2 text-right text-[10px] text-stone-400">
                        {(msg.latency_ms / 1000).toFixed(1)}s
                      </div>
                    )}
                  </div>

                  {msg.preview && (
                    <OrderPreviewCard
                      preview={msg.preview}
                      isActive={
                        Boolean(activePreview) &&
                        activePreview?.confirmation_id === msg.preview.confirmation_id
                      }
                      disabled={streaming}
                      onQuickConfirm={() => void sendMessage("Yes, please place the order")}
                      onQuickEdit={(editPrompt) => void sendMessage(editPrompt)}
                    />
                  )}

                  {msg.order && (
                    <LiveOrderTracker
                      initialOrder={msg.order}
                      token={token}
                      onOrderUpdated={onOrderChange}
                    />
                  )}
                </div>
              </div>
            )
          )
        )}
        <div ref={bottomRef} />
      </div>

      {/* Composer */}
      <form
        onSubmit={handleSubmit}
        className="border-t border-stone-100 bg-stone-50/70 px-4 py-3"
      >
        <div className="flex items-end gap-2 rounded-2xl border border-stone-200 bg-white px-3.5 py-2 shadow-2xs focus-within:border-orange-400">
          <textarea
            rows={1}
            value={input}
            disabled={!user || streaming}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={
              user
                ? 'Ask Genie to order food, edit your cart ("make it two"), or reply "yes" to confirm...'
                : "Sign in to start ordering with Genie..."
            }
            className="max-h-28 min-h-[24px] w-full resize-none bg-transparent py-1 text-sm text-stone-900 placeholder:text-stone-400 focus:outline-none disabled:cursor-not-allowed"
          />

          {streaming ? (
            <button
              type="button"
              onClick={() => abortRef.current?.abort()}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-stone-800 px-3 py-2 text-xs font-semibold text-white transition hover:bg-stone-950"
            >
              <Square className="h-3 w-3 fill-current" />
              Stop
            </button>
          ) : (
            <button
              type="submit"
              disabled={!user || !input.trim()}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-orange-600 px-3.5 py-2 text-xs font-semibold text-white shadow-2xs transition hover:bg-orange-700 disabled:opacity-40"
            >
              <Send className="h-3.5 w-3.5" />
              Send
            </button>
          )}
        </div>
      </form>
    </section>
  );
}
