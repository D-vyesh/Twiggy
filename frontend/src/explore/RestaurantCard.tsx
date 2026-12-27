import { Clock, MapPin } from "lucide-react";
import { cn } from "../lib/cn";
import { formatINR, priceBand } from "../lib/format";
import type { Restaurant } from "../lib/types";
import { DishImage, Rating, VegMark } from "../components/ui/Food";

export function RestaurantCard({ restaurant, onOpen, index = 0 }: { restaurant: Restaurant; onOpen: () => void; index?: number }) {
  const closed = !restaurant.is_open;
  // Prefer top safe/matching dish photo so veg/Jain users & dish searches always preview a matching dish
  const coverSrc = restaurant.matching_dishes[0]?.image_url || restaurant.image_url;
  const coverAlt = restaurant.matching_dishes[0]?.name
    ? `${restaurant.matching_dishes[0].name} at ${restaurant.name}`
    : `${restaurant.name} — ${restaurant.cuisine}`;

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
      <div className="relative h-40 overflow-hidden bg-stone-100 dark:bg-night-700">
        <DishImage
          src={coverSrc}
          alt={coverAlt}
          cuisine={restaurant.cuisine}
          priority={index < 6}
          className="h-full w-full"
          imgClassName="transition-transform duration-500 ease-out group-hover:scale-105"
          emojiClassName="text-[64px]"
        />
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/55 via-black/10 to-black/15" />
        <div className="absolute left-3 top-3 flex items-center gap-1.5">
          {closed ? (
            <span className="rounded-full bg-stone-900/80 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider text-white backdrop-blur">
              Closed
            </span>
          ) : (
            <span className="inline-flex items-center gap-1 rounded-full bg-white/95 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider text-emerald-700 shadow-xs backdrop-blur">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" /> Open
            </span>
          )}
        </div>
        <div className="absolute bottom-3 left-3 inline-flex items-center gap-1 rounded-lg bg-white/95 px-2 py-1 text-[11px] font-bold text-stone-800 shadow-sm backdrop-blur">
          <Clock className="h-3 w-3 text-brand-600" /> {restaurant.estimated_eta_minutes} min
        </div>
        {restaurant.matching_dishes[0]?.name && (
          <div className="absolute bottom-3 right-3 max-w-[55%] truncate rounded-lg bg-black/55 px-2 py-1 text-[10.5px] font-semibold text-white backdrop-blur-sm">
            {restaurant.matching_dishes[0].name}
          </div>
        )}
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
                className="inline-flex max-w-full items-center gap-1.5 rounded-lg bg-stone-50 py-1 pl-1 pr-2 text-[11px] font-medium text-stone-700 dark:bg-white/[0.04] dark:text-stone-300"
              >
                <DishImage
                  src={d.image_url}
                  alt={d.name}
                  cuisine={restaurant.cuisine}
                  className="h-5 w-5 shrink-0 rounded-md ring-1 ring-black/5 dark:ring-white/10"
                  emojiClassName="text-[10px]"
                />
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
