import { Ban, Heart, RotateCcw } from "lucide-react";
import { DishImage } from "../components/ui/Food";
import { useAuth } from "../context/AuthContext";
import { formatINR } from "../lib/format";
import type { UserPreferences } from "../lib/types";

interface PreferencesCardProps {
  preferences: UserPreferences | null;
  onOrderUsual: (prompt: string) => void;
}

export function PreferencesCard({ preferences, onOrderUsual }: PreferencesCardProps) {
  const { user } = useAuth();
  if (!preferences || preferences.usual_dishes.length === 0) {
    return null;
  }

  return (
    <section className="card p-5">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-rose-50 text-rose-600 dark:bg-rose-500/15 dark:text-rose-300">
            <Heart className="h-4 w-4" />
          </span>
          <div>
            <h2 className="text-sm font-extrabold text-stone-900 dark:text-white">Your Usuals</h2>
            <p className="text-[11px] text-stone-500 dark:text-stone-400">
              {preferences.total_past_orders} past{" "}
              {preferences.total_past_orders === 1 ? "order" : "orders"} · guardrail-verified
            </p>
          </div>
        </div>
      </div>

      <ul className="mt-3.5 space-y-2">
        {preferences.usual_dishes.slice(0, 3).map((dish) => {
          const sameCity =
            !user || dish.restaurant_city.toLowerCase() === user.city.toLowerCase();
          const canOrder = dish.safe_for_user && dish.restaurant_is_open && sameCity;
          return (
            <li
              key={dish.dish_id}
              className="flex items-center justify-between gap-2.5 rounded-2xl bg-stone-50 px-3 py-2.5 text-xs dark:bg-white/[0.04]"
            >
              <DishImage
                src={dish.image_url}
                alt={dish.dish_name}
                className="h-10 w-10 shrink-0 rounded-xl ring-1 ring-stone-200/70 dark:ring-white/10"
                emojiClassName="text-base"
              />
              <div className="min-w-0 flex-1">
                <div className="truncate font-bold text-stone-900 dark:text-white">
                  {dish.dish_name}
                </div>
                <div className="truncate text-[11px] text-stone-500 dark:text-stone-400">
                  {dish.restaurant_name} · {formatINR(dish.unit_price)} · {dish.order_count}×
                </div>
                {!dish.safe_for_user && dish.safety_note && (
                  <div className="mt-1 inline-flex items-center gap-1 text-[10.5px] font-semibold text-red-600 dark:text-red-400">
                    <Ban className="h-3 w-3" /> {dish.safety_note}
                  </div>
                )}
              </div>
              {canOrder ? (
                <button
                  type="button"
                  onClick={() =>
                    onOrderUsual(`Order my usual ${dish.dish_name} from ${dish.restaurant_name}`)
                  }
                  className="inline-flex shrink-0 items-center gap-1 rounded-xl bg-white px-2.5 py-1.5 text-[11px] font-bold text-brand-600 shadow-2xs ring-1 ring-stone-200/80 transition hover:bg-brand-50 dark:bg-white/10 dark:text-brand-300 dark:ring-white/10 dark:hover:bg-brand-500/20"
                >
                  <RotateCcw className="h-3 w-3" /> Order
                </button>
              ) : (
                <span className="shrink-0 rounded-lg bg-stone-200/70 px-2 py-1 text-[10px] font-semibold text-stone-500 dark:bg-white/10 dark:text-stone-400">
                  {!dish.safe_for_user ? "Blocked" : !dish.restaurant_is_open ? "Closed" : dish.restaurant_city}
                </span>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
