import { useState } from "react";
import {
  AlertTriangle,
  Clock,
  History,
  Loader2,
  Minus,
  Plus,
  RotateCcw,
  ShieldAlert,
  ShoppingBag,
  Sparkles,
  Trash2,
} from "lucide-react";
import {
  clearCartRequest,
  updateCartItemRequest,
} from "../lib/api";
import type { Cart, Order, OrderPreview, UserProfile } from "../lib/types";
import { LiveOrderTracker } from "./LiveOrderTracker";

interface CartSidebarProps {
  token: string | null;
  user: UserProfile | null;
  cart: Cart | null;
  activePreview: OrderPreview | null;
  orders: Order[];
  chatStreaming: boolean;
  onOpenAuth: () => void;
  onCartMutated: (cart: Cart) => void;
  onOrderUpdated: (order: Order) => void;
  onSendChatPrompt: (prompt: string) => void;
}

export function CartSidebar({
  token,
  user,
  cart,
  activePreview,
  orders,
  chatStreaming,
  onOpenAuth,
  onCartMutated,
  onOrderUpdated,
  onSendChatPrompt,
}: CartSidebarProps) {
  const [tab, setTab] = useState<"cart" | "orders">("cart");
  const [mutatingDishId, setMutatingDishId] = useState<string | null>(null);
  const [clearing, setClearing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const activeOrders = orders.filter(
    (o) => o.status !== "DELIVERED" && o.status !== "CANCELLED"
  );
  const itemCount = cart?.item_count ?? 0;

  const handleUpdateQty = async (dishId: string, nextQty: number) => {
    if (!token || mutatingDishId) return;
    setMutatingDishId(dishId);
    setError(null);
    try {
      const updated = await updateCartItemRequest(token, dishId, nextQty);
      onCartMutated(updated);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to update cart");
    } finally {
      setMutatingDishId(null);
    }
  };

  const handleClear = async () => {
    if (!token || clearing) return;
    setClearing(true);
    setError(null);
    try {
      const updated = await clearCartRequest(token);
      onCartMutated(updated);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to clear cart");
    } finally {
      setClearing(false);
    }
  };

  return (
    <div className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
      <div className="grid grid-cols-2 rounded-xl bg-stone-100 p-1 text-xs font-semibold">
        <button
          type="button"
          onClick={() => setTab("cart")}
          className={`flex items-center justify-center gap-1.5 rounded-lg py-1.5 transition ${
            tab === "cart"
              ? "bg-white text-stone-900 shadow-2xs"
              : "text-stone-600 hover:text-stone-900"
          }`}
        >
          <ShoppingBag className="h-3.5 w-3.5 text-orange-600" />
          <span>Live Cart</span>
          <span className="rounded-full bg-orange-100 px-1.5 py-0.5 text-[10px] font-bold text-orange-900">
            {itemCount}
          </span>
        </button>

        <button
          type="button"
          onClick={() => setTab("orders")}
          className={`flex items-center justify-center gap-1.5 rounded-lg py-1.5 transition ${
            tab === "orders"
              ? "bg-white text-stone-900 shadow-2xs"
              : "text-stone-600 hover:text-stone-900"
          }`}
        >
          <History className="h-3.5 w-3.5 text-orange-600" />
          <span>Orders</span>
          {activeOrders.length > 0 ? (
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-1.5 py-0.5 text-[10px] font-bold text-emerald-800">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-600" />
              {activeOrders.length}
            </span>
          ) : (
            <span className="rounded-full bg-stone-200/80 px-1.5 py-0.5 text-[10px] text-stone-700">
              {orders.length}
            </span>
          )}
        </button>
      </div>

      {!user || !token ? (
        <div className="mt-4 text-center">
          <p className="text-xs text-stone-500">
            Sign in to view your isolated per-user cart and live order streams.
          </p>
          <button
            type="button"
            onClick={onOpenAuth}
            className="mt-3 w-full rounded-xl bg-orange-600 py-2 text-xs font-semibold text-white hover:bg-orange-700"
          >
            Sign In to Order
          </button>
        </div>
      ) : tab === "cart" ? (
        <div className="mt-4">
          {error && (
            <div className="mb-3 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
              {error}
            </div>
          )}

          {!cart || cart.items.length === 0 ? (
            <div className="rounded-xl border border-dashed border-stone-200 bg-stone-50/70 px-4 py-6 text-center">
              <ShoppingBag className="mx-auto h-6 w-6 text-stone-400" />
              <p className="mt-2 text-xs font-medium text-stone-700">Your cart is empty</p>
              <p className="mt-1 text-[11px] text-stone-500">
                Ask Genie for a craving in chat—items added via{" "}
                <code className="rounded bg-white px-1 py-0.5">add_to_cart</code> appear here
                live.
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              <div className="flex items-start justify-between gap-2 border-b border-stone-100 pb-2.5">
                <div>
                  <div className="text-xs font-bold text-stone-900">
                    {cart.restaurant_name}
                  </div>
                  <div className="mt-0.5 flex items-center gap-2 text-[11px] text-stone-500">
                    <span>{cart.restaurant_id}</span>
                    {cart.estimated_eta_minutes && (
                      <span className="inline-flex items-center gap-1 text-orange-700 font-medium">
                        <Clock className="h-3 w-3" />
                        ~{cart.estimated_eta_minutes} min
                      </span>
                    )}
                  </div>
                </div>
                <button
                  type="button"
                  disabled={clearing || chatStreaming}
                  onClick={handleClear}
                  className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-medium text-stone-500 hover:bg-red-50 hover:text-red-700 disabled:opacity-50"
                >
                  {clearing ? (
                    <Loader2 className="h-3 w-3 animate-spin" />
                  ) : (
                    <Trash2 className="h-3 w-3" />
                  )}
                  Clear
                </button>
              </div>

              <div className="max-h-64 divide-y divide-stone-100 overflow-y-auto pr-0.5">
                {cart.items.map((item) => {
                  const busy = mutatingDishId === item.dish_id;
                  return (
                    <div key={item.dish_id} className="py-2 text-xs">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5">
                            <span
                              className={`inline-block h-2 w-2 shrink-0 rounded-full ${
                                item.veg_type === "veg"
                                  ? "bg-emerald-600"
                                  : item.veg_type === "egg"
                                    ? "bg-amber-500"
                                    : "bg-red-600"
                              }`}
                            />
                            <span className="truncate font-medium text-stone-900">
                              {item.dish_name}
                            </span>
                          </div>
                          <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] text-stone-500">
                            <span>₹{item.unit_price} each</span>
                            {item.jain_friendly && (
                              <span className="rounded bg-emerald-50 px-1 py-0.2 text-[10px] font-semibold text-emerald-700">
                                Jain
                              </span>
                            )}
                            <span>· Spice {item.spice_level}/5</span>
                          </div>
                        </div>
                        <span className="shrink-0 font-semibold text-stone-900">
                          ₹{item.line_total}
                        </span>
                      </div>

                      <div className="mt-2 flex items-center justify-between">
                        <span className="font-mono text-[10px] text-stone-400">
                          {item.dish_id}
                        </span>
                        <div className="inline-flex items-center rounded-lg border border-stone-200 bg-stone-50">
                          <button
                            type="button"
                            disabled={busy || chatStreaming}
                            onClick={() => handleUpdateQty(item.dish_id, item.quantity - 1)}
                            className="px-2 py-1 text-stone-600 hover:text-orange-700 disabled:opacity-40"
                            aria-label={`Decrease ${item.dish_name}`}
                          >
                            <Minus className="h-3 w-3" />
                          </button>
                          <span className="min-w-6 text-center text-xs font-semibold text-stone-900">
                            {busy ? "…" : item.quantity}
                          </span>
                          <button
                            type="button"
                            disabled={busy || chatStreaming}
                            onClick={() => handleUpdateQty(item.dish_id, item.quantity + 1)}
                            className="px-2 py-1 text-stone-600 hover:text-orange-700 disabled:opacity-40"
                            aria-label={`Increase ${item.dish_name}`}
                          >
                            <Plus className="h-3 w-3" />
                          </button>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>

              <div className="rounded-xl bg-stone-50 p-3 text-xs">
                <div className="flex items-center justify-between font-bold text-stone-900">
                  <span>Subtotal</span>
                  <span>₹{cart.subtotal}</span>
                </div>
                <div className="mt-1 flex items-center justify-between text-[11px] text-stone-500">
                  <span>Default Budget</span>
                  <span className={cart.exceeds_budget ? "font-semibold text-amber-700" : ""}>
                    ₹{cart.default_budget}
                  </span>
                </div>
                <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-stone-200">
                  <div
                    className={`h-full rounded-full transition-all ${
                      cart.requires_high_value_confirm
                        ? "bg-red-600"
                        : cart.exceeds_budget
                          ? "bg-amber-500"
                          : "bg-emerald-600"
                    }`}
                    style={{
                      width: `${Math.min(
                        100,
                        Math.round((cart.subtotal / Math.max(1, cart.default_budget)) * 100)
                      )}%`,
                    }}
                  />
                </div>
              </div>

              {cart.exceeds_budget && (
                <div className="flex items-center gap-1.5 rounded-xl border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-[11px] font-medium text-amber-900">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-600" />
                  <span>Above your ₹{cart.default_budget} default budget</span>
                </div>
              )}

              {cart.requires_high_value_confirm && (
                <div className="flex items-center gap-1.5 rounded-xl border border-red-200 bg-red-50 px-2.5 py-1.5 text-[11px] font-medium text-red-900">
                  <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-red-600" />
                  <span>&gt; ₹2,000 high-value 2-step confirmation active</span>
                </div>
              )}

              <button
                type="button"
                disabled={chatStreaming}
                onClick={() =>
                  onSendChatPrompt(
                    activePreview
                      ? "Yes, please place the order"
                      : "Preview my cart so I can confirm the order"
                  )
                }
                className="flex w-full items-center justify-center gap-1.5 rounded-xl bg-orange-600 px-3 py-2.5 text-xs font-semibold text-white shadow-xs transition hover:bg-orange-700 disabled:opacity-50"
              >
                <Sparkles className="h-3.5 w-3.5" />
                {activePreview
                  ? `Confirm Order in Genie (₹${cart.subtotal})`
                  : `Preview & Checkout via Genie (₹${cart.subtotal})`}
              </button>
            </div>
          )}
        </div>
      ) : (
        <div className="mt-4 space-y-3">
          {orders.length === 0 ? (
            <div className="rounded-xl border border-dashed border-stone-200 bg-stone-50/70 px-4 py-6 text-center text-xs text-stone-500">
              No orders placed yet. Confirm a preview in chat to watch live SSE delivery
              transitions!
            </div>
          ) : (
            <div className="max-h-96 space-y-3 overflow-y-auto pr-0.5">
              {orders.slice(0, 6).map((ord) => (
                <div key={ord.id}>
                  <LiveOrderTracker
                    initialOrder={ord}
                    token={token}
                    onOrderUpdated={onOrderUpdated}
                    compact
                  />
                  {(ord.status === "DELIVERED" || ord.status === "CANCELLED") && (
                    <button
                      type="button"
                      disabled={chatStreaming}
                      onClick={() =>
                        onSendChatPrompt(
                          `Reorder ${ord.items
                            .map((i) => `${i.quantity}x ${i.dish_name}`)
                            .join(", ")} from ${ord.restaurant_name}`
                        )
                      }
                      className="mt-1.5 inline-flex items-center gap-1 text-[11px] font-semibold text-orange-700 hover:underline disabled:opacity-50"
                    >
                      <RotateCcw className="h-3 w-3" />
                      Reorder with Genie
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
