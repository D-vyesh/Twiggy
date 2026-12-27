import { useEffect, useState } from "react";
import {
  CheckCircle2,
  Clock,
  Loader2,
  MapPin,
  Package,
  Truck,
  XCircle,
} from "lucide-react";
import { cancelOrderRequest, streamOrderEvents } from "../lib/api";
import type { Order, OrderStage } from "../lib/types";

interface LiveOrderTrackerProps {
  initialOrder: Order;
  token: string | null;
  onOrderUpdated?: (order: Order) => void;
  compact?: boolean;
}

const ORDERED_STAGES: { key: OrderStage; label: string }[] = [
  { key: "PLACED", label: "Placed" },
  { key: "ACCEPTED", label: "Accepted" },
  { key: "PREPARING", label: "Preparing" },
  { key: "OUT_FOR_DELIVERY", label: "Out for Delivery" },
  { key: "DELIVERED", label: "Delivered" },
];

const CANCELLABLE: ReadonlySet<OrderStage> = new Set([
  "PLACED",
  "ACCEPTED",
  "PREPARING",
]);

export function LiveOrderTracker({
  initialOrder,
  token,
  onOrderUpdated,
  compact = false,
}: LiveOrderTrackerProps) {
  const [order, setOrder] = useState<Order>(initialOrder);
  const [liveConnected, setLiveConnected] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [cancelError, setCancelError] = useState<string | null>(null);

  useEffect(() => {
    setOrder(initialOrder);
  }, [initialOrder]);

  useEffect(() => {
    if (!token) return;
    if (order.status === "DELIVERED" || order.status === "CANCELLED") {
      setLiveConnected(false);
      return;
    }

    const controller = new AbortController();
    setLiveConnected(true);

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
          onOrderUpdated?.(updated);
          if (eventName === "order_terminal") {
            setLiveConnected(false);
          }
        }
      },
      controller.signal
    )
      .catch(() => {
        // Silent teardown on abort or transient disconnect
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLiveConnected(false);
        }
      });

    return () => {
      controller.abort();
      setLiveConnected(false);
    };
  }, [token, order.id, order.status, onOrderUpdated]);

  const handleCancel = async () => {
    if (!token || cancelling) return;
    setCancelling(true);
    setCancelError(null);
    try {
      const updated = await cancelOrderRequest(token, order.id);
      setOrder(updated);
      onOrderUpdated?.(updated);
    } catch (err: unknown) {
      setCancelError(err instanceof Error ? err.message : "Could not cancel order");
    } finally {
      setCancelling(false);
    }
  };

  const currentStageIndex = ORDERED_STAGES.findIndex((s) => s.key === order.status);
  const isCancelled = order.status === "CANCELLED";
  const isDelivered = order.status === "DELIVERED";

  return (
    <div className="mt-3 overflow-hidden rounded-2xl border border-stone-200 bg-white text-xs shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-stone-100 bg-stone-50/90 px-4 py-2.5">
        <div className="flex items-center gap-2">
          {isCancelled ? (
            <XCircle className="h-4 w-4 text-red-600" />
          ) : isDelivered ? (
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          ) : (
            <Truck className="h-4 w-4 text-orange-600" />
          )}
          <div>
            <div className="flex items-center gap-1.5">
              <span className="font-mono font-bold text-stone-900">{order.id}</span>
              {liveConnected && (
                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-800">
                  <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-600" />
                  LIVE SSE
                </span>
              )}
            </div>
            <div className="text-[11px] text-stone-500">{order.restaurant_name}</div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <span
            className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
              isCancelled
                ? "bg-red-100 text-red-800"
                : isDelivered
                  ? "bg-emerald-100 text-emerald-800"
                  : "bg-orange-100 text-orange-900"
            }`}
          >
            {order.status.replace(/_/g, " ")}
          </span>
          <span className="font-bold text-stone-900">₹{order.total_amount}</span>
        </div>
      </div>

      <div className="space-y-3 p-4">
        {!isCancelled && (
          <div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-stone-100">
              <div
                className={`h-full rounded-full transition-all duration-500 ${
                  isDelivered ? "bg-emerald-600" : "bg-orange-600"
                }`}
                style={{ width: `${Math.max(8, order.progress_percent)}%` }}
              />
            </div>

            {!compact && (
              <div className="mt-2 grid grid-cols-5 gap-1 text-[10px]">
                {ORDERED_STAGES.map((stage, idx) => {
                  const done = currentStageIndex >= idx;
                  const active = currentStageIndex === idx;
                  return (
                    <div
                      key={stage.key}
                      className={`text-center font-medium ${
                        active
                          ? "font-bold text-orange-700"
                          : done
                            ? "text-emerald-700"
                            : "text-stone-400"
                      }`}
                    >
                      {stage.label}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-stone-600">
          <span className="inline-flex items-center gap-1">
            <Package className="h-3.5 w-3.5 text-stone-400" />
            {order.items.map((it) => `${it.quantity}× ${it.dish_name}`).join(", ")}
          </span>
          {!isDelivered && !isCancelled && (
            <span className="inline-flex items-center gap-1 font-medium text-stone-700">
              <Clock className="h-3.5 w-3.5 text-orange-600" />
              ETA {order.eta_minutes} min
            </span>
          )}
        </div>

        <div className="flex items-center justify-between gap-2 text-[11px] text-stone-500">
          <span className="inline-flex items-center gap-1 truncate">
            <MapPin className="h-3.5 w-3.5 shrink-0 text-stone-400" />
            <span className="truncate">{order.delivery_address}</span>
          </span>

          {CANCELLABLE.has(order.status) && token && (
            <button
              type="button"
              disabled={cancelling}
              onClick={handleCancel}
              className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-red-200 bg-red-50 px-2.5 py-1 text-[11px] font-semibold text-red-700 transition hover:bg-red-100 disabled:opacity-50"
            >
              {cancelling && <Loader2 className="h-3 w-3 animate-spin" />}
              Cancel Order
            </button>
          )}
        </div>

        {cancelError && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-2.5 py-1.5 text-[11px] text-red-800">
            {cancelError}
          </div>
        )}
      </div>
    </div>
  );
}
