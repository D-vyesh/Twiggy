import { useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import {
  cancelOrderRequest,
  fetchContextSuggestions,
  fetchPreferences,
  listOrders,
} from "../lib/api";
import { STATUS_LABELS } from "../lib/format";
import { useHashTab } from "../lib/hooks";
import type {
  ContextualSuggestions,
  HealthStatus,
  Order,
  OrderStatus,
  UserPreferences,
} from "../lib/types";
import { CartPanel } from "../cart/CartPanel";
import { CheckoutModal } from "../cart/CheckoutModal";
import { MobileCartBar } from "../cart/MobileCartBar";
import { ChatPanel } from "../chat/ChatPanel";
import { ExplorePanel } from "../explore/ExplorePanel";
import { GroupOrderPanel } from "../group/GroupOrderPanel";
import { AppHeader, MobileTabBar, TAB_ORDER, type WorkspaceTab } from "../layout/AppHeader";
import { OrdersPanel } from "../orders/OrdersPanel";
import { PreferencesCard } from "../profile/PreferencesCard";
import { SafetyProfileCard } from "../profile/SafetyProfileCard";

interface WorkspaceProps {
  health: HealthStatus | null;
  healthError: string | null;
  onOpenProfile: () => void;
  pendingGroupCode?: string | null;
  onConsumePendingGroupCode?: () => void;
}

export function Workspace({
  health,
  healthError,
  onOpenProfile,
  pendingGroupCode = null,
  onConsumePendingGroupCode,
}: WorkspaceProps) {
  const { token, user } = useAuth();
  const toast = useToast();
  const [tab, setTab] = useHashTab<WorkspaceTab>(TAB_ORDER, "genie");

  const [checkoutOpen, setCheckoutOpen] = useState(false);
  const [orders, setOrders] = useState<Order[]>([]);
  const [ordersLoading, setOrdersLoading] = useState(false);
  const [ordersError, setOrdersError] = useState<string | null>(null);
  const [focusedOrderId, setFocusedOrderId] = useState<string | null>(null);

  const [preferences, setPreferences] = useState<UserPreferences | null>(null);
  const [contextSuggestions, setContextSuggestions] = useState<ContextualSuggestions | null>(null);
  const [queuedPrompt, setQueuedPrompt] = useState<{ id: number; text: string } | null>(null);
  const [incomingGroupCode, setIncomingGroupCode] = useState<string | null>(null);

  useEffect(() => {
    if (!pendingGroupCode) return;
    setIncomingGroupCode(pendingGroupCode);
    setTab("group");
    onConsumePendingGroupCode?.();
  }, [pendingGroupCode, setTab, onConsumePendingGroupCode]);

  const prevStatusRef = useRef<Record<string, OrderStatus>>({});

  const loadPreferences = useCallback(async () => {
    if (!token) return;
    try {
      setPreferences(await fetchPreferences(token));
    } catch {
      /* optional G2 endpoint */
    }
  }, [token]);

  useEffect(() => {
    void loadPreferences();
  }, [loadPreferences, user]);

  useEffect(() => {
    if (!token) return;
    let active = true;
    fetchContextSuggestions(token)
      .then((data) => {
        if (active) setContextSuggestions(data);
      })
      .catch(() => {
        /* optional B4 endpoint */
      });
    return () => {
      active = false;
    };
  }, [token, user?.city, user?.diet, user?.allergens]);

  const notifyTransition = useCallback(
    (ord: Order) => {
      const prev = prevStatusRef.current[ord.id];
      if (prev && prev !== ord.status) {
        const label = STATUS_LABELS[ord.status] ?? ord.status;
        if (ord.status === "DELIVERED") {
          toast.success(`Delivered from ${ord.restaurant_name}!`, {
            description: "Enjoy your meal.",
          });
        } else if (ord.status !== "CANCELLED") {
          toast.info(`${ord.restaurant_name}: ${label}`);
        }
      }
      prevStatusRef.current[ord.id] = ord.status;
    },
    [toast]
  );

  const loadOrders = useCallback(
    async (silent = false) => {
      if (!token) return;
      if (!silent) {
        setOrdersLoading(true);
        setOrdersError(null);
      }
      try {
        const fetched = await listOrders(token);
        for (const ord of fetched) {
          notifyTransition(ord);
        }
        setOrders(fetched);
      } catch (err) {
        if (!silent) {
          setOrdersError(err instanceof Error ? err.message : "Could not load orders");
        }
      } finally {
        if (!silent) setOrdersLoading(false);
      }
    },
    [token, notifyTransition]
  );

  useEffect(() => {
    void loadOrders(false);
  }, [loadOrders]);

  const activeOrders = orders.filter(
    (o) => o.status !== "DELIVERED" && o.status !== "CANCELLED"
  );
  const hasActiveOrder = activeOrders.length > 0;

  // Fallback 8s poll alongside live SSE streams
  useEffect(() => {
    if (!hasActiveOrder) return;
    const id = window.setInterval(() => {
      void loadOrders(true);
    }, 8000);
    return () => window.clearInterval(id);
  }, [hasActiveOrder, loadOrders]);

  const upsertOrder = useCallback(
    (updated: Order) => {
      notifyTransition(updated);
      setOrders((prev) => {
        const exists = prev.some((o) => o.id === updated.id);
        return exists
          ? prev.map((o) => (o.id === updated.id ? updated : o))
          : [updated, ...prev];
      });
      void loadPreferences();
    },
    [notifyTransition, loadPreferences]
  );

  const handleCheckoutOrderPlaced = useCallback(
    (newOrder: Order) => {
      upsertOrder(newOrder);
      setFocusedOrderId(newOrder.id);
      setTab("orders");
    },
    [upsertOrder, setTab]
  );

  const handleCancelOrder = useCallback(
    async (orderId: string) => {
      if (!token) return;
      try {
        const updated = await cancelOrderRequest(token, orderId);
        prevStatusRef.current[updated.id] = updated.status;
        setOrders((prev) => prev.map((o) => (o.id === updated.id ? updated : o)));
        toast.info("Order cancelled", { description: updated.restaurant_name });
      } catch (err) {
        toast.error("Couldn't cancel order", {
          description: err instanceof Error ? err.message : undefined,
        });
      }
    },
    [token, toast]
  );

  const sendPromptToGenie = useCallback(
    (prompt: string) => {
      setTab("genie");
      setQueuedPrompt({ id: Date.now(), text: prompt });
    },
    [setTab]
  );

  const handleGroupOrderPlaced = useCallback(
    (ord: Order) => {
      upsertOrder(ord);
      setFocusedOrderId(ord.id);
    },
    [upsertOrder]
  );

  const handleConsumeInviteCode = useCallback(() => {
    setIncomingGroupCode(null);
  }, []);

  const clearQueuedPrompt = useCallback(() => setQueuedPrompt(null), []);

  return (
    <div className="relative flex min-h-screen flex-col">
      {/* Subtle warm ambient glow */}
      <div className="pointer-events-none fixed inset-x-0 top-0 -z-10 h-96 overflow-hidden">
        <div className="absolute -left-28 -top-36 h-80 w-80 rounded-full bg-brand-300/20 blur-[110px] dark:bg-brand-500/10" />
        <div className="absolute right-0 -top-24 h-72 w-72 rounded-full bg-rose-300/15 blur-[110px] dark:bg-chili-500/10" />
      </div>

      <AppHeader
        tab={tab}
        onTab={setTab}
        health={health}
        healthError={healthError}
        hasActiveOrder={hasActiveOrder}
        onOpenProfile={onOpenProfile}
      />

      <main className="mx-auto grid w-full max-w-7xl flex-1 grid-cols-1 gap-6 px-4 pb-36 pt-6 sm:px-6 md:pb-12 lg:grid-cols-12">
        <div className="min-w-0 lg:col-span-8">
          {tab === "genie" && (
            <ChatPanel
              health={health}
              preferences={preferences}
              contextSuggestions={contextSuggestions}
              activeOrders={activeOrders}
              allOrders={orders}
              queuedPrompt={queuedPrompt}
              onConsumeQueuedPrompt={clearQueuedPrompt}
              onGoExplore={() => setTab("explore")}
              onOrderUpdated={upsertOrder}
              onCancelOrder={handleCancelOrder}
            />
          )}
          {tab === "explore" && <ExplorePanel onAskGenie={sendPromptToGenie} />}
          {tab === "group" && (
            <GroupOrderPanel
              initialInviteCode={incomingGroupCode}
              onConsumeInviteCode={handleConsumeInviteCode}
              onOrderPlaced={handleGroupOrderPlaced}
              onCancelPlacedOrder={handleCancelOrder}
            />
          )}
          {tab === "orders" && (
            <OrdersPanel
              orders={orders}
              loading={ordersLoading}
              error={ordersError}
              focusedOrderId={focusedOrderId}
              onRefresh={() => void loadOrders(false)}
              onCancelOrder={handleCancelOrder}
              onLiveOrderUpdate={upsertOrder}
              onReorderInGenie={sendPromptToGenie}
              onBrowse={() => setTab("explore")}
            />
          )}
        </div>

        <aside className="hidden lg:col-span-4 lg:block">
          <div className="sticky top-22 space-y-5">
            <CartPanel
              onCheckout={() => setCheckoutOpen(true)}
              onBrowse={tab !== "explore" ? () => setTab("explore") : undefined}
            />
            <PreferencesCard
              preferences={preferences}
              onOrderUsual={sendPromptToGenie}
            />
            <SafetyProfileCard onEdit={onOpenProfile} />
          </div>
        </aside>
      </main>

      <MobileCartBar
        onCheckout={() => setCheckoutOpen(true)}
        onBrowse={() => setTab("explore")}
      />
      <MobileTabBar tab={tab} onTab={setTab} hasActiveOrder={hasActiveOrder} />

      <CheckoutModal
        open={checkoutOpen}
        onClose={() => setCheckoutOpen(false)}
        onOrderPlaced={handleCheckoutOrderPlaced}
      />
    </div>
  );
}
