import { AlertTriangle, Compass, Receipt, RefreshCw } from "lucide-react";
import type { Order } from "../lib/types";
import { Button } from "../components/ui/Button";
import { EmptyState, Skeleton } from "../components/ui/Feedback";
import { OrderTimelineCard } from "./OrderTimeline";

interface OrdersPanelProps {
  orders: Order[];
  loading: boolean;
  error: string | null;
  focusedOrderId: string | null;
  onRefresh: () => void;
  onCancelOrder: (orderId: string) => Promise<void>;
  onLiveOrderUpdate: (order: Order) => void;
  onReorderInGenie: (prompt: string) => void;
  onBrowse: () => void;
}

export function OrdersPanel({
  orders,
  loading,
  error,
  focusedOrderId,
  onRefresh,
  onCancelOrder,
  onLiveOrderUpdate,
  onReorderInGenie,
  onBrowse,
}: OrdersPanelProps) {
  const activeOrders = orders.filter((o) => o.status !== "DELIVERED" && o.status !== "CANCELLED");
  const pastOrders = orders.filter((o) => o.status === "DELIVERED" || o.status === "CANCELLED");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold text-stone-900 sm:text-3xl dark:text-white">
            Your <span className="text-brand-gradient">Orders</span>
          </h1>
          <p className="mt-1 text-sm text-stone-500 dark:text-stone-400">
            {activeOrders.length > 0
              ? "Streaming live status updates over Server-Sent Events as the kitchen and rider progress."
              : "Live order progress and past order history."}
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={onRefresh}
          leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
        >
          Refresh
        </Button>
      </div>

      {error ? (
        <div className="card">
          <EmptyState
            icon={<AlertTriangle className="h-7 w-7" />}
            title="Couldn't load orders"
            description={error}
            action={
              <Button variant="outline" size="sm" onClick={onRefresh}>
                Try again
              </Button>
            }
          />
        </div>
      ) : loading && orders.length === 0 ? (
        <div className="space-y-4">
          <div className="card space-y-3 p-6">
            <Skeleton className="h-6 w-1/3" />
            <Skeleton className="h-3 w-full" />
            <Skeleton className="h-14 w-full" />
          </div>
          <div className="card space-y-3 p-6">
            <Skeleton className="h-6 w-1/4" />
            <Skeleton className="h-10 w-full" />
          </div>
        </div>
      ) : orders.length === 0 ? (
        <div className="card">
          <EmptyState
            icon={<Receipt className="h-7 w-7" />}
            title="No orders placed yet"
            description="Ask Genie or add dishes from Explore and confirm your preview to watch live SSE tracking here."
            action={
              <Button size="sm" onClick={onBrowse} leftIcon={<Compass className="h-4 w-4" />}>
                Explore restaurants
              </Button>
            }
          />
        </div>
      ) : (
        <div className="space-y-8">
          {activeOrders.length > 0 && (
            <section className="space-y-4">
              <h2 className="text-xs font-bold uppercase tracking-[0.14em] text-brand-600 dark:text-brand-400">
                Active right now ({activeOrders.length})
              </h2>
              {activeOrders.map((order) => (
                <OrderTimelineCard
                  key={order.id}
                  order={order}
                  highlighted={order.id === focusedOrderId}
                  onCancel={onCancelOrder}
                  onLiveUpdate={onLiveOrderUpdate}
                  onReorderInGenie={onReorderInGenie}
                />
              ))}
            </section>
          )}

          {pastOrders.length > 0 && (
            <section className="space-y-4">
              <h2 className="text-xs font-bold uppercase tracking-[0.14em] text-stone-400 dark:text-stone-500">
                Order history ({pastOrders.length})
              </h2>
              {pastOrders.map((order) => (
                <OrderTimelineCard
                  key={order.id}
                  order={order}
                  highlighted={order.id === focusedOrderId}
                  onCancel={onCancelOrder}
                  onLiveUpdate={onLiveOrderUpdate}
                  onReorderInGenie={onReorderInGenie}
                />
              ))}
            </section>
          )}
        </div>
      )}
    </div>
  );
}
