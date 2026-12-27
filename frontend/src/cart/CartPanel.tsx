import { AlertTriangle, ArrowRight, Clock, ShieldAlert, ShoppingBag, Sparkles, Store, Trash2 } from "lucide-react";
import { useCart } from "../context/CartContext";
import { cn } from "../lib/cn";
import { formatINR } from "../lib/format";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { EmptyState, Skeleton } from "../components/ui/Feedback";
import { DishImage, VegMark } from "../components/ui/Food";
import { QuantityStepper } from "../components/ui/Stepper";

interface CartPanelProps {
  onCheckout: () => void;
  onBrowse?: () => void;
  embedded?: boolean;
}

export function CartPanel({ onCheckout, onBrowse, embedded = false }: CartPanelProps) {
  const { cart, loading, pending, setQuantity, clear } = useCart();

  const hasItems = Boolean(cart && cart.items.length > 0);
  const budgetRatio = cart && cart.default_budget > 0
    ? Math.min(100, Math.round((cart.subtotal / cart.default_budget) * 100))
    : 0;

  return (
    <section className={cn(!embedded && "card p-5", embedded && "flex flex-1 flex-col overflow-hidden")}>
      {/* Header */}
      <div className={cn("flex items-center justify-between gap-2", embedded && "px-5 pt-3 pb-3 border-b border-stone-100 dark:border-white/[0.06]")}>
        <div className="flex items-center gap-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-brand-50 text-brand-600 dark:bg-brand-500/15 dark:text-brand-300">
            <ShoppingBag className="h-4 w-4" />
          </span>
          <div>
            <h2 className="text-sm font-extrabold text-stone-900 dark:text-white">Live Cart</h2>
            {cart && cart.item_count > 0 && (
              <p className="text-[11px] font-medium text-stone-500 dark:text-stone-400">
                {cart.item_count} {cart.item_count === 1 ? "item" : "items"}
              </p>
            )}
          </div>
        </div>
        {hasItems && (
          <button
            type="button"
            disabled={Boolean(pending.__clear__)}
            onClick={() => void clear()}
            className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-semibold text-stone-400 transition hover:bg-red-50 hover:text-red-600 disabled:opacity-50 dark:hover:bg-red-500/10 dark:hover:text-red-300"
          >
            <Trash2 className="h-3.5 w-3.5" /> Clear
          </button>
        )}
      </div>

      {loading && !cart ? (
        <div className={cn("space-y-3", embedded ? "p-5" : "mt-4")}>
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-14 w-full" />
          <Skeleton className="h-10 w-full" />
        </div>
      ) : !hasItems || !cart ? (
        <div className={cn(embedded ? "flex-1 overflow-y-auto" : "mt-2")}>
          <EmptyState
            className="py-7"
            icon={<ShoppingBag className="h-6 w-6" />}
            title="Your cart is empty"
            description="Ask Genie for something tasty or pick dishes straight from Explore."
            action={
              onBrowse ? (
                <Button variant="subtle" size="sm" onClick={onBrowse} rightIcon={<Sparkles className="h-3.5 w-3.5" />}>
                  Browse restaurants
                </Button>
              ) : undefined
            }
          />
        </div>
      ) : (
        <div className={cn("flex flex-col", embedded ? "flex-1 overflow-hidden" : "mt-4")}>
          {/* Restaurant summary banner */}
          <div className={cn(embedded && "px-5 pt-3")}>
            <div className="flex items-center justify-between gap-2 rounded-2xl bg-stone-50 px-3.5 py-2.5 dark:bg-white/[0.04]">
              <div className="flex min-w-0 items-center gap-2">
                <Store className="h-4 w-4 shrink-0 text-brand-500" />
                <span className="truncate text-xs font-bold text-stone-900 dark:text-white">
                  {cart.restaurant_name ?? "Selected Restaurant"}
                </span>
              </div>
              <div className="flex shrink-0 items-center gap-1.5">
                {cart.restaurant_is_open === false ? (
                  <Badge tone="danger">Closed</Badge>
                ) : cart.estimated_eta_minutes != null ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-white px-2 py-0.5 text-[11px] font-bold text-stone-700 shadow-2xs dark:bg-white/10 dark:text-stone-200">
                    <Clock className="h-3 w-3 text-brand-500" /> {cart.estimated_eta_minutes}m
                  </span>
                ) : null}
              </div>
            </div>
          </div>

          {/* Line items */}
          <ul
            className={cn(
              "divide-y divide-stone-100 dark:divide-white/[0.06]",
              embedded ? "flex-1 overflow-y-auto px-5 py-2" : "mt-3 max-h-72 overflow-y-auto pr-0.5"
            )}
          >
            {cart.items.map((item) => (
              <li key={item.dish_id} className="flex items-center justify-between gap-2.5 py-2.5">
                <DishImage
                  src={item.image_url}
                  alt={item.dish_name}
                  className="h-10 w-10 shrink-0 rounded-xl ring-1 ring-stone-200/70 dark:ring-white/10"
                  emojiClassName="text-base"
                />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-1.5">
                    <VegMark type={item.veg_type} className="h-3.5 w-3.5 [&>span]:h-1.5 [&>span]:w-1.5" />
                    <p className="truncate text-[13px] font-semibold text-stone-900 dark:text-white">
                      {item.dish_name}
                    </p>
                  </div>
                  <p className="mt-0.5 pl-5 text-[11px] text-stone-500 dark:text-stone-400">
                    {formatINR(item.unit_price)} each ·{" "}
                    <span className="font-bold text-stone-800 dark:text-stone-200">{formatINR(item.line_total)}</span>
                  </p>
                </div>
                <QuantityStepper
                  size="sm"
                  quantity={item.quantity}
                  loading={Boolean(pending[item.dish_id])}
                  onChange={(next) => void setQuantity(item.dish_id, next)}
                />
              </li>
            ))}
          </ul>

          {/* Footer: budget meter + warnings + CTA */}
          <div className={cn("space-y-3 border-t border-stone-100 pt-3.5 dark:border-white/[0.06]", embedded && "px-5 pb-5 bg-white dark:bg-night-800")}>
            {/* Budget meter */}
            <div>
              <div className="flex items-center justify-between text-xs">
                <span className="font-medium text-stone-500 dark:text-stone-400">
                  Budget tracker ({formatINR(cart.default_budget)})
                </span>
                <span
                  className={cn(
                    "font-bold tabular-nums",
                    cart.requires_high_value_confirm
                      ? "text-red-600 dark:text-red-400"
                      : cart.exceeds_budget
                        ? "text-amber-600 dark:text-amber-400"
                        : "text-emerald-600 dark:text-emerald-400"
                  )}
                >
                  {formatINR(cart.subtotal)} / {formatINR(cart.default_budget)}
                </span>
              </div>
              <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-stone-100 dark:bg-white/[0.07]">
                <div
                  style={{ width: `${budgetRatio}%` }}
                  className={cn(
                    "h-full rounded-full transition-all duration-300",
                    cart.requires_high_value_confirm
                      ? "bg-gradient-to-r from-red-500 to-rose-600"
                      : cart.exceeds_budget
                        ? "bg-gradient-to-r from-amber-400 to-orange-500"
                        : "bg-brand-gradient"
                  )}
                />
              </div>
            </div>

            {cart.exceeds_budget && !cart.requires_high_value_confirm && (
              <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50/80 px-3 py-2 text-[11.5px] font-medium text-amber-800 dark:border-amber-500/25 dark:bg-amber-500/10 dark:text-amber-300">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>
                  Above your {formatINR(cart.default_budget)} default budget by{" "}
                  <strong>{formatINR(cart.subtotal - cart.default_budget)}</strong>.
                </span>
              </div>
            )}

            {cart.requires_high_value_confirm && (
              <div className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50/80 px-3 py-2 text-[11.5px] font-medium text-red-800 dark:border-red-500/25 dark:bg-red-500/10 dark:text-red-300">
                <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>High-value guardrail (&gt;₹2,000): requires a second confirmation at checkout.</span>
              </div>
            )}

            {cart.restaurant_is_open === false && (
              <div className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs font-semibold text-red-700 dark:border-red-500/25 dark:bg-red-500/10 dark:text-red-300">
                This restaurant is currently closed. Clear cart to order elsewhere.
              </div>
            )}

            <div className="flex items-center justify-between pt-0.5">
              <span className="text-xs font-semibold text-stone-500 dark:text-stone-400">Total payable</span>
              <span className="font-display text-lg font-extrabold tabular-nums text-stone-900 dark:text-white">
                {formatINR(cart.subtotal)}
              </span>
            </div>

            <Button
              fullWidth
              size="md"
              disabled={cart.restaurant_is_open === false}
              onClick={onCheckout}
              rightIcon={<ArrowRight className="h-4 w-4" />}
            >
              Review &amp; confirm order
            </Button>
          </div>
        </div>
      )}
    </section>
  );
}
