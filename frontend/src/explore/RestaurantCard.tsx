import { Clock, MapPin } from "lucide-react";
import { cn } from "../lib/cn";
import { cuisineVisual, formatINR, priceBand } from "../lib/format";
import type { Restaurant } from "../lib/types";
import { Rating, VegMark } from "../components/ui/Food";

export function RestaurantCard({ restaurant, onOpen, index = 0 }: { restaurant: Restaurant; onOpen: () => void; index?: number }) {
  const visual = cuisineVisual(restaurant.cuisine);
  const closed = !restaurant.is_open;

  return (
    <button
      type="button"
      onClick={onOpen}
      style={{ animationDelay: `${Math.min(index, 12) * 40}ms` }}
      className={cn(
        "card group flex animate-slide-up flex-col overflow-hidden text-left transition-all duration-300 hover:-translate-y-1 hover:shadow-[0_22px_44px_-22px_rgba(234,88,12,0.45)]",
        closed && "opacity-70 saturate-50 hover:opacity-90"
      )}
    >
      <div className={cn("relative h-32 overflow-hidden bg-gradient-to-br", visual.gradient)}>
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_20%_20%,rgba(255,255,255,0.35),transparent_45%)]" />
        <div className="absolute inset-0 opacity-25 [background-image:radial-gradient(rgba(255,255,255,0.7)_1px,transparent_1px)] [background-size:14px_14px]" />
        <span className="absolute -bottom-3 right-3 text-[64px] leading-none drop-shadow-[0_8px_16px_rgba(0,0,0,0.25)] transition-transform duration-500 group-hover:-rotate-6 group-hover:scale-110">
          {visual.emoji}
        </span>
        <div className="absolute left-3 top-3 flex items-center gap-1.5">
          {closed ? (
            <span className="rounded-full bg-stone-900/75 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider text-white backdrop-blur">
              Closed
            </span>
          ) : (
            <span className="inline-flex items-center gap-1 rounded-full bg-white/90 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider text-emerald-700 backdrop-blur">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" /> Open
            </span>
          )}
        </div>
        <div className="absolute bottom-3 left-3 inline-flex items-center gap-1 rounded-lg bg-white/95 px-2 py-1 text-[11px] font-bold text-stone-800 shadow-sm">
          <Clock className="h-3 w-3 text-brand-600" /> {restaurant.estimated_eta_minutes} min
        </div>
      </div>

      <div className="flex flex-1 flex-col p-4">
        <div className="flex items-start justify-between gap-2">
          <h3 className="line-clamp-1 text-[15px] font-bold text-stone-900 dark:text-white">{restaurant.name}</h3>
          <Rating value={restaurant.rating} />
        </div>
        <p className="mt-0.5 flex items-center gap-1.5 text-xs text-stone-500 dark:text-stone-400">
          <span className="font-medium text-stone-700 dark:text-stone-300">{restaurant.cuisine}</span>
          <span>·</span>
          <span className="font-semibold tracking-wider text-stone-600 dark:text-stone-300">{priceBand(restaurant.price_band)}</span>
          <span>·</span>
          <MapPin className="h-3 w-3" />
          {restaurant.distance_km.toFixed(1)} km
        </p>
        {restaurant.description && (
          <p className="mt-2 line-clamp-2 text-xs leading-relaxed text-stone-500 dark:text-stone-400">{restaurant.description}</p>
        )}

        {restaurant.matching_dishes.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5 border-t border-dashed border-stone-200 pt-3 dark:border-white/10">
            {restaurant.matching_dishes.slice(0, 3).map((d) => (
              <span
                key={d.id}
                className="inline-flex max-w-full items-center gap-1 rounded-lg bg-stone-50 px-2 py-1 text-[11px] font-medium text-stone-700 dark:bg-white/[0.04] dark:text-stone-300"
              >
                <VegMark type={d.veg_type} className="h-3 w-3 [&>span]:h-1.5 [&>span]:w-1.5" />
                <span className="truncate">{d.name}</span>
                <span className="font-bold text-stone-900 dark:text-white">{formatINR(d.price)}</span>
              </span>
            ))}
          </div>
        )}
        {restaurant.matching_dishes.length === 0 && restaurant.min_dish_price != null && (
          <p className="mt-auto pt-3 text-xs text-stone-500 dark:text-stone-400">
            Dishes from <span className="font-bold text-stone-800 dark:text-stone-200">{formatINR(restaurant.min_dish_price)}</span>
          </p>
        )}
      </div>
    </button>
  );
}
