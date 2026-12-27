import { useEffect, useState } from "react";
import {
  Bike,
  Check,
  CheckCircle2,
  ChefHat,
  Clock,
  MapPin,
  PartyPopper,
  Radio,
  Receipt,
  RotateCcw,
  XCircle,
} from "lucide-react";
import type { ReactNode } from "react";
import { useAuth } from "../context/AuthContext";
import { streamOrderEvents } from "../lib/api";
import { cn } from "../lib/cn";
import { formatClock, formatINR, formatRelativeTime, STATUS_LABELS } from "../lib/format";
import { CANCELLABLE_STAGES, ORDER_STAGES, type Order, type OrderStatus } from "../lib/types";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { DishImage } from "../components/ui/Food";

const STAGE_ICONS: Record<OrderStatus, ReactNode> = {
  PLACED: <Receipt className="h-4 w-4" />,
  ACCEPTED: <CheckCircle2 className="h-4 w-4" />,
  PREPARING: <ChefHat className="h-4 w-4" />,
  OUT_FOR_DELIVERY: <Bike className="h-4 w-4" />,
  DELIVERED: <PartyPopper className="h-4 w-4" />,
  CANCELLED: <XCircle className="h-4 w-4" />,
};

interface OrderTimelineCardProps {
  order: Order;
  highlighted?: boolean;
  compact?: boolean;
  onCancel: (orderId: string) => Promise<void>;
  onLiveUpdate?: (order: Order) => void;
  onReorderInGenie?: (prompt: string) => void;
}

export function OrderTimelineCard({
  order: propOrder,
  highlighted,
  compact = false,
  onCancel,
  onLiveUpdate,
  onReorderInGenie,
}: OrderTimelineCardProps) {
  const { token } = useAuth();
  const [order, setOrder] = useState<Order>(propOrder);
  const [sseConnected, setSseConnected] = useState(false);
  const [confirmingCancel, setConfirmingCancel] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [statusFeed, setStatusFeed] = useState<Array<{ status: OrderStatus; at: string }>>(() => [
    { status: propOrder.status, at: propOrder.placed_at },
  ]);

  useEffect(() => {
    setOrder(propOrder);
    setStatusFeed((prev) => {
      if (prev.some((entry) => entry.status === propOrder.status)) {
        return prev;
      }
      return [...prev, { status: propOrder.status, at: new Date().toISOString() }];
    });
  }, [propOrder]);

  const isCancelled = order.status === "CANCELLED";
  const isDelivered = order.status === "DELIVERED";
  const isActive = !isCancelled && !isDelivered;
  const canCancel = CANCELLABLE_STAGES.includes(order.status);
  const currentIdx = ORDER_STAGES.indexOf(order.status);

  // Live SSE push stream for active orders (G3)
  useEffect(() => {
    if (!token || !isActive) {
      setSseConnected(false);
      return;
    }
    const controller = new AbortController();
    setSseConnected(true);

    streamOrderEvents(
      token,
      order.id,
      (eventName, data) => {
        if (
          (eventName === "order_status" || eventName === "order_terminal") &&
          data &&
          typeof data === "object"
        ) {
          const updated = data as Order;
          setOrder(updated);
          setStatusFeed((prev) => {
            if (prev.some((entry) => entry.status === updated.status)) {
              return prev;
            }
            return [...prev, { status: updated.status, at: new Date().toISOString() }];
          });
          onLiveUpdate?.(updated);
          if (eventName === "order_terminal") {
            setSseConnected(false);
          }
        }
      },
      controller.signal
    )
      .catch(() => {
        /* fallback polling in Workspace handles disconnects */
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setSseConnected(false);
        }
      });

    return () => {
      controller.abort();
      setSseConnected(false);
    };
  }, [token, order.id, isActive, onLiveUpdate]);

  const handleConfirmCancel = async () => {
    setCancelling(true);
    try {
      await onCancel(order.id);
      setConfirmingCancel(false);
    } finally {
      setCancelling(false);
    }
  };

  return (
    <article
      className={cn(
        "card overflow-hidden transition-all",
        compact ? "p-4" : "p-5 sm:p-6",
        highlighted && "ring-2 ring-brand-400/70",
        isCancelled && "opacity-75"
      )}
    >
      {/* Top row */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h3 className={cn("font-extrabold text-stone-900 dark:text-white", compact ? "text-sm" : "text-lg")}>
              {order.restaurant_name}
            </h3>
            <Badge
              tone={isCancelled ? "danger" : isDelivered ? "success" : "brand"}
              size={compact ? "sm" : "md"}
            >
              {isActive && (
                <span className="relative flex h-2 w-2">
                  <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-brand-400 opacity-75" />
                  <span className="relative inline-flex h-2 w-2 rounded-full bg-brand-500" />
                </span>
              )}
              {STATUS_LABELS[order.status] ?? order.status}
            </Badge>
            {sseConnected && (
              <Badge tone="success" size="sm">
                <Radio className="h-2.5 w-2.5 animate-pulse" /> LIVE SSE
              </Badge>
            )}
          </div>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-stone-500 dark:text-stone-400">
            <span className="font-mono text-[11px]">#{order.id.slice(0, 8)}</span>
            <span>·</span>
            <span>Placed {formatRelativeTime(order.placed_at)}</span>
            {isActive && (
              <>
                <span>·</span>
                <span className="inline-flex items-center gap-1 font-semibold text-stone-700 dark:text-stone-200">
                  <Clock className="h-3 w-3 text-brand-500" /> ~{order.eta_minutes} min ETA
                </span>
              </>
            )}
          </p>
        </div>
        <div className="text-right">
          <div className={cn("font-display font-extrabold tabular-nums text-stone-900 dark:text-white", compact ? "text-base" : "text-xl")}>
            {formatINR(order.total_amount)}
          </div>
          <div className="text-[11px] text-stone-500 dark:text-stone-400">
            {(() => {
              const count = order.items.reduce((acc, i) => acc + i.quantity, 0);
              return `${count} ${count === 1 ? "item" : "items"}`;
            })()}
          </div>
        </div>
      </div>

      {/* Progress timeline */}
      {!isCancelled ? (
        <div className={cn(compact ? "mt-3.5" : "mt-5")}>
          <div className="h-2 overflow-hidden rounded-full bg-stone-100 dark:bg-white/[0.07]">
            <div
              style={{ width: `${Math.max(8, order.progress_percent)}%` }}
              className={cn(
                "h-full rounded-full transition-all duration-700",
                isDelivered ? "bg-emerald-500" : "bg-brand-gradient"
              )}
            />
          </div>
          {compact ? (
            <div className="mt-3 space-y-2.5">
              <ol className="grid grid-cols-5 gap-1">
                {ORDER_STAGES.map((stage, idx) => {
                  const done = currentIdx > idx || isDelivered;
                  const current = currentIdx === idx && !isDelivered;
                  return (
                    <li key={stage} className="flex flex-col items-center text-center">
                      <span
                        className={cn(
                          "flex h-6 w-6 items-center justify-center rounded-full border text-[10px] transition-all",
                          done
                            ? "border-emerald-500 bg-emerald-500 text-white"
                            : current
                              ? "border-brand-500 bg-brand-50 text-brand-600 ring-2 ring-brand-500/20 dark:bg-brand-500/20 dark:text-brand-300"
                              : "border-stone-200 bg-stone-50 text-stone-400 dark:border-white/10 dark:bg-white/[0.03] dark:text-stone-500"
                        )}
                      >
                        {done ? (
                          <Check className="h-3 w-3" strokeWidth={3} />
                        ) : current ? (
                          <span className="h-2 w-2 animate-pulse rounded-full bg-brand-500" />
                        ) : (
                          idx + 1
                        )}
                      </span>
                      <span
                        className={cn(
                          "mt-1 text-[9.5px] font-semibold leading-tight",
                          current
                            ? "text-brand-600 dark:text-brand-300"
                            : done
                              ? "text-stone-700 dark:text-stone-200"
                              : "text-stone-400 dark:text-stone-500"
                        )}
                      >
                        {STATUS_LABELS[stage]}
                      </span>
                    </li>
                  );
                })}
              </ol>

              {statusFeed.length > 0 && (
                <div className="rounded-xl bg-stone-50/90 px-3 py-2 text-[11px] dark:bg-white/[0.04]">
                  <div className="mb-1 flex items-center justify-between text-[10px] font-bold uppercase tracking-wider text-stone-400">
                    <span>Live order feed</span>
                    <span>{sseConnected ? "SSE connected" : isDelivered ? "Complete" : "Synced"}</span>
                  </div>
                  <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
                    {statusFeed.map((entry, idx) => (
                      <span
                        key={`${entry.status}-${idx}`}
                        className="inline-flex items-center gap-1 font-medium text-stone-700 dark:text-stone-200"
                      >
                        <span
                          className={cn(
                            "h-1.5 w-1.5 rounded-full",
                            entry.status === "DELIVERED" ? "bg-emerald-500" : "bg-brand-500"
                          )}
                        />
                        <span>{STATUS_LABELS[entry.status] ?? entry.status}</span>
                        <span className="font-mono text-[10px] text-stone-400">
                          {formatClock(entry.at)}
                        </span>
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ) : (
            <ol className="mt-4 grid grid-cols-5 gap-1">
              {ORDER_STAGES.map((stage, idx) => {
                const done = currentIdx > idx || isDelivered;
                const current = currentIdx === idx && !isDelivered;
                return (
                  <li key={stage} className="flex flex-col items-center text-center">
                    <span
                      className={cn(
                        "flex h-9 w-9 items-center justify-center rounded-2xl border transition-all",
                        done
                          ? "border-emerald-500 bg-emerald-500 text-white shadow-xs"
                          : current
                            ? "border-brand-400 bg-brand-50 text-brand-600 ring-4 ring-brand-500/15 dark:border-brand-500 dark:bg-brand-500/15 dark:text-brand-300"
                            : "border-stone-200 bg-stone-50 text-stone-400 dark:border-white/10 dark:bg-white/[0.03] dark:text-stone-500"
                      )}
                    >
                      {done ? <Check className="h-4 w-4" strokeWidth={3} /> : STAGE_ICONS[stage]}
                    </span>
                    <span
                      className={cn(
                        "mt-1.5 text-[10.5px] font-semibold leading-tight sm:text-xs",
                        current
                          ? "text-brand-600 dark:text-brand-300"
                          : done
                            ? "text-stone-800 dark:text-stone-200"
                            : "text-stone-400 dark:text-stone-500"
                      )}
                    >
                      {STATUS_LABELS[stage]}
                    </span>
                  </li>
                );
              })}
            </ol>
          )}
        </div>
      ) : (
        <div className="mt-4 flex items-center gap-2 rounded-2xl border border-red-200/80 bg-red-50/70 px-3.5 py-2.5 text-xs font-semibold text-red-700 dark:border-red-500/25 dark:bg-red-500/10 dark:text-red-300">
          <XCircle className="h-4 w-4 shrink-0" />
          Order cancelled {order.cancelled_at ? formatRelativeTime(order.cancelled_at) : ""}
        </div>
      )}

      {/* Items + Address + Actions */}
      <div className="mt-4 flex flex-col gap-3 border-t border-stone-100 pt-3.5 sm:flex-row sm:items-center sm:justify-between dark:border-white/[0.06]">
        <div className="space-y-1.5 text-xs">
          <div className="flex flex-wrap gap-1.5">
            {order.items.map((item) => (
              <span
                key={item.dish_id}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-lg bg-stone-100 py-1 pl-1 pr-2.5 font-medium text-stone-700 dark:bg-white/[0.05] dark:text-stone-300",
                  isCancelled && "line-through"
                )}
              >
                <DishImage
                  src={item.image_url}
                  alt={item.dish_name}
                  className="h-5 w-5 shrink-0 rounded-md ring-1 ring-black/5 dark:ring-white/10"
                  emojiClassName="text-[10px]"
                />
                <span>{item.dish_name}</span>
                <strong className="text-stone-900 dark:text-white">×{item.quantity}</strong>
              </span>
            ))}
          </div>
          <p className="flex items-center gap-1.5 text-stone-500 dark:text-stone-400">
            <MapPin className="h-3.5 w-3.5 shrink-0" />
            <span className="truncate">{order.delivery_address}</span>
          </p>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          {!isActive && onReorderInGenie && (
            <Button
              size="xs"
              variant="subtle"
              leftIcon={<RotateCcw className="h-3 w-3" />}
              onClick={() =>
                onReorderInGenie(
                  `Reorder ${order.items.map((i) => `${i.quantity}x ${i.dish_name}`).join(", ")} from ${order.restaurant_name}`
                )
              }
            >
              Reorder in Genie
            </Button>
          )}

          {canCancel && (
            <div>
              {confirmingCancel ? (
                <div className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50/70 p-1.5 dark:border-red-500/30 dark:bg-red-500/10">
                  <span className="px-2 text-xs font-semibold text-red-800 dark:text-red-200">Cancel?</span>
                  <Button size="xs" variant="danger" loading={cancelling} onClick={() => void handleConfirmCancel()}>
                    Yes, cancel
                  </Button>
                  <Button size="xs" variant="ghost" disabled={cancelling} onClick={() => setConfirmingCancel(false)}>
                    Keep
                  </Button>
                </div>
              ) : (
                <Button size="xs" variant="outline" onClick={() => setConfirmingCancel(true)}>
                  Cancel order
                </Button>
              )}
            </div>
          )}
        </div>
      </div>
    </article>
  );
}
