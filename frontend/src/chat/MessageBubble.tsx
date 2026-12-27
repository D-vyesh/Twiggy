import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Compass,
  KeyRound,
  Loader2,
  MapPin,
  ShieldAlert,
  Sparkles,
  Volume2,
  VolumeX,
} from "lucide-react";
import { FormattedMessage } from "../components/FormattedMessage";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Avatar, DishImage, VegMark } from "../components/ui/Food";
import { cn } from "../lib/cn";
import { formatClock, formatINR } from "../lib/format";
import type { ChatMessageItem, Order, OrderPreview } from "../lib/types";
import { OrderTimelineCard } from "../orders/OrderTimeline";
import { ToolCallCard } from "./ToolCallCard";

interface InlinePreviewProps {
  preview: OrderPreview;
  isActive: boolean;
  disabled?: boolean;
  onConfirm: () => void;
  onEdit: (prompt: string) => void;
}

function InlineOrderPreview({ preview, isActive, disabled, onConfirm, onEdit }: InlinePreviewProps) {
  return (
    <div className="overflow-hidden rounded-2xl border border-brand-200/90 bg-white text-xs shadow-sm dark:border-brand-500/30 dark:bg-night-800">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-brand-100 bg-brand-50/70 px-4 py-2.5 dark:border-brand-500/20 dark:bg-brand-500/10">
        <div>
          <div className="text-[10.5px] font-bold uppercase tracking-wider text-brand-700 dark:text-brand-300">
            Order Preview · Confirmation Required
          </div>
          <div className="text-sm font-extrabold text-stone-900 dark:text-white">{preview.restaurant_name}</div>
        </div>
        <Badge tone="brand">
          <Clock className="h-3 w-3" /> ~{preview.eta_minutes} min ETA
        </Badge>
      </div>

      <div className="space-y-2.5 p-4">
        <div className="divide-y divide-stone-100 dark:divide-white/[0.06]">
          {preview.items.map((item) => (
            <div key={item.dish_id} className="flex items-center justify-between gap-2 py-1.5">
              <div className="flex min-w-0 items-center gap-2">
                <DishImage
                  src={item.image_url}
                  alt={item.dish_name}
                  className="h-9 w-9 shrink-0 rounded-lg ring-1 ring-stone-200/70 dark:ring-white/10"
                  emojiClassName="text-sm"
                />
                <VegMark type={item.veg_type} className="h-3.5 w-3.5 [&>span]:h-1.5 [&>span]:w-1.5" />
                <span className="truncate font-semibold text-stone-900 dark:text-white">
                  {item.quantity} × {item.dish_name}
                </span>
              </div>
              <span className="shrink-0 font-bold tabular-nums text-stone-800 dark:text-stone-200">
                {formatINR(item.line_total)}
              </span>
            </div>
          ))}
        </div>

        <div className="flex items-center justify-between border-t border-dashed border-stone-200 pt-2.5 text-sm font-extrabold text-stone-900 dark:border-white/10 dark:text-white">
          <span>Total payable</span>
          <span>{formatINR(preview.total_amount)}</span>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-stone-50 px-3 py-2 text-[11px] text-stone-600 dark:bg-white/[0.04] dark:text-stone-300">
          <span className="inline-flex min-w-0 items-center gap-1.5">
            <MapPin className="h-3.5 w-3.5 shrink-0 text-brand-500" />
            <span className="truncate">{preview.delivery_address}</span>
          </span>
          <code className="inline-flex items-center gap-1 rounded bg-white px-1.5 py-0.5 font-mono text-[10px] font-semibold text-stone-700 ring-1 ring-stone-200/80 dark:bg-white/10 dark:text-stone-200 dark:ring-white/10">
            <KeyRound className="h-2.5 w-2.5 text-brand-500" />
            {preview.confirmation_id.slice(0, 12)}
          </code>
        </div>

        {preview.exceeds_budget && preview.budget_warning && (
          <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] font-medium text-amber-900 dark:border-amber-500/25 dark:bg-amber-500/10 dark:text-amber-200">
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
            <span>{preview.budget_warning}</span>
          </div>
        )}

        {preview.requires_high_value_confirm && (
          <div className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-[11px] font-medium text-red-900 dark:border-red-500/25 dark:bg-red-500/10 dark:text-red-200">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
            <span>
              {preview.high_value_warning ??
                "Orders above ₹2,000 require two separate confirmations before placement."}
            </span>
          </div>
        )}

        {isActive && (
          <div className="flex flex-wrap items-center gap-2 pt-1">
            <Button
              size="xs"
              disabled={disabled}
              onClick={onConfirm}
              leftIcon={<CheckCircle2 className="h-3.5 w-3.5" />}
            >
              {preview.requires_high_value_confirm
                ? `Yes, confirm ${formatINR(preview.total_amount)} order`
                : `Yes, place order (${formatINR(preview.total_amount)})`}
            </Button>
            {preview.items.some((item) => item.quantity < 2) && (
              <Button
                size="xs"
                variant="outline"
                disabled={disabled}
                onClick={() => onEdit("Make it two")}
              >
                Make it two
              </Button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

interface MessageBubbleProps {
  message: ChatMessageItem;
  userName: string;
  activeConfirmationId?: string | null;
  streaming?: boolean;
  ttsSupported?: boolean;
  isSpeaking?: boolean;
  onSpeak?: (text: string, messageId: string) => void;
  onStopSpeaking?: () => void;
  onQuickPrompt: (prompt: string) => void;
  onOrderUpdated: (order: Order) => void;
  onCancelOrder: (orderId: string) => Promise<void>;
  onExplore?: () => void;
}

export function MessageBubble({
  message,
  userName,
  activeConfirmationId,
  streaming,
  ttsSupported = false,
  isSpeaking = false,
  onSpeak,
  onStopSpeaking,
  onQuickPrompt,
  onOrderUpdated,
  onCancelOrder,
  onExplore,
}: MessageBubbleProps) {
  const isUser = message.role === "user";

  if (isUser) {
    return (
      <div className="flex animate-slide-up items-end justify-end gap-2.5">
        <div className="max-w-[82%] sm:max-w-[75%]">
          <div className="rounded-2xl rounded-br-md bg-brand-gradient px-4 py-3 text-sm leading-relaxed text-white shadow-[0_10px_24px_-12px_rgba(234,88,12,0.7)]">
            <p className="whitespace-pre-wrap">{message.content}</p>
          </div>
          <p className="mt-1 pr-1 text-right text-[10.5px] text-stone-400">
            {formatClock(message.created_at)}
          </p>
        </div>
        <Avatar name={userName} size="sm" />
      </div>
    );
  }

  return (
    <div className="flex animate-slide-up items-start gap-3">
      <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-brand-gradient text-white shadow-sm">
        <Sparkles className="h-4 w-4" />
      </span>
      <div className="min-w-0 max-w-[88%] flex-1 space-y-2.5 sm:max-w-[84%]">
        {message.tool_calls && message.tool_calls.length > 0 && (
          <div className="space-y-1.5">
            <div className="flex items-center justify-between px-1 text-[10.5px] font-semibold text-stone-400">
              <span>
                MCP Tool Trace · {message.tool_calls.length}{" "}
                {message.tool_calls.length === 1 ? "call" : "calls"}
              </span>
              <span className="font-mono tabular-nums">
                {message.tool_calls.some((t) => t.running)
                  ? "streaming…"
                  : `${message.tool_calls.reduce((sum, t) => sum + (t.duration_ms || 0), 0)}ms total`}
              </span>
            </div>
            {message.tool_calls.map((tc) => (
              <ToolCallCard key={tc.call_id} trace={tc} />
            ))}
          </div>
        )}

        {(message.content || message.streaming) && (
          <div
            className={cn(
              "rounded-2xl rounded-tl-md border px-4 py-3 text-sm leading-relaxed shadow-2xs",
              message.tone === "error"
                ? "border-red-200 bg-red-50/80 text-red-900 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-200"
                : message.tone === "notice"
                  ? "border-brand-200/80 bg-brand-50/60 text-stone-800 dark:border-brand-500/25 dark:bg-brand-500/10 dark:text-stone-100"
                  : "border-stone-200/80 bg-cream/70 text-stone-800 dark:border-white/10 dark:bg-night-700 dark:text-stone-100"
            )}
          >
            {message.content ? (
              <div>
                <FormattedMessage content={message.content} />
                {message.streaming && (
                  <span
                    aria-label="Streaming response"
                    className="ml-1 inline-block h-3.5 w-1.5 animate-pulse rounded-xs bg-brand-500 align-middle"
                  />
                )}
              </div>
            ) : (
              <div className="flex items-center gap-2 text-xs font-medium text-stone-500 dark:text-stone-400">
                <Loader2 className="h-3.5 w-3.5 animate-spin text-brand-500" />
                <span>Genie is thinking…</span>
              </div>
            )}

            {message.tone === "notice" && onExplore && (
              <div className="mt-3">
                <Button
                  size="xs"
                  variant="outline"
                  onClick={onExplore}
                  leftIcon={<Compass className="h-3.5 w-3.5" />}
                >
                  Open Explore &amp; order live
                </Button>
              </div>
            )}
          </div>
        )}

        {message.preview && (
          <InlineOrderPreview
            preview={message.preview}
            isActive={Boolean(
              activeConfirmationId &&
                activeConfirmationId === message.preview.confirmation_id,
            )}
            disabled={streaming}
            onConfirm={() => onQuickPrompt("Yes, please place the order")}
            onEdit={(p) => onQuickPrompt(p)}
          />
        )}

        {message.order && (
          <OrderTimelineCard
            order={message.order}
            compact
            onCancel={onCancelOrder}
            onLiveUpdate={onOrderUpdated}
            onReorderInGenie={(p) => onQuickPrompt(p)}
          />
        )}

        <div className="flex items-center gap-2 pl-1 text-[10.5px] text-stone-400">
          <span>
            Genie · {formatClock(message.created_at)}
            {message.latency_ms && !message.streaming
              ? ` · ${(message.latency_ms / 1000).toFixed(1)}s`
              : ""}
          </span>
          {ttsSupported && message.content && !message.streaming && onSpeak && (
            <button
              type="button"
              onClick={() => (isSpeaking ? onStopSpeaking?.() : onSpeak(message.content, message.id))}
              aria-label={isSpeaking ? "Stop reading reply" : "Read reply aloud"}
              className="inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[10px] font-semibold text-stone-500 transition hover:bg-stone-100 hover:text-brand-600 dark:text-stone-400 dark:hover:bg-white/10 dark:hover:text-brand-300"
            >
              {isSpeaking ? (
                <>
                  <VolumeX className="h-3 w-3 text-rose-500" /> Stop
                </>
              ) : (
                <>
                  <Volume2 className="h-3 w-3" /> Listen
                </>
              )}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
