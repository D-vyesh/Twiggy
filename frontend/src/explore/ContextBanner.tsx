import { useState } from "react";
import {
  Clock,
  Cloud,
  CloudRain,
  CloudSun,
  Moon,
  Plus,
  Sun,
} from "lucide-react";
import { useCart } from "../context/CartContext";
import { formatINR } from "../lib/format";
import type { ContextualSuggestions, SuggestedDish } from "../lib/types";
import { Badge } from "../components/ui/Badge";
import { DishImage, VegMark } from "../components/ui/Food";
import { GenieIcon } from "../components/ui/GenieLogo";

interface ContextBannerProps {
  suggestions: ContextualSuggestions | null;
  activeCuisine: string | null;
  onSelectCuisine: (cuisine: string) => void;
  onAskGenie: (prompt: string) => void;
}

function WeatherGlyph({ icon }: { icon: ContextualSuggestions["weather"]["icon"] }) {
  switch (icon) {
    case "rain":
      return <CloudRain className="h-5 w-5 text-sky-500" />;
    case "sun":
      return <Sun className="h-5 w-5 text-amber-500" />;
    case "cloud":
      return <Cloud className="h-5 w-5 text-slate-500" />;
    case "moon":
      return <Moon className="h-5 w-5 text-indigo-400" />;
    default:
      return <CloudSun className="h-5 w-5 text-amber-500" />;
  }
}

export function ContextBanner({
  suggestions,
  activeCuisine,
  onSelectCuisine,
  onAskGenie,
}: ContextBannerProps) {
  const { add } = useCart();
  const [addingId, setAddingId] = useState<string | null>(null);

  if (!suggestions) return null;

  const handleQuickAdd = async (dish: SuggestedDish) => {
    setAddingId(dish.dish_id);
    try {
      await add(dish.dish_id, dish.dish_name, 1);
    } finally {
      setAddingId(null);
    }
  };

  return (
    <section className="card overflow-hidden border-brand-200/70 bg-gradient-to-br from-brand-50/70 via-white to-amber-50/40 p-4 sm:p-5 dark:border-brand-500/20 dark:from-brand-500/10 dark:via-night-800 dark:to-amber-500/5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-white shadow-xs ring-1 ring-stone-200/70 dark:bg-white/10 dark:ring-white/10">
            <WeatherGlyph icon={suggestions.weather.icon} />
          </span>
          <div>
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge tone="brand">
                {Math.round(suggestions.weather.temperature_c)}°C · {suggestions.weather.condition}
              </Badge>
              <Badge tone="neutral">
                <Clock className="h-3 w-3" /> {suggestions.meal_slot_label} ({suggestions.local_time_label})
              </Badge>
            </div>
            <h2 className="mt-1.5 text-base font-extrabold text-stone-900 dark:text-white">
              {suggestions.headline}
            </h2>
            <p className="mt-0.5 text-xs text-stone-600 dark:text-stone-300">{suggestions.reason}</p>
          </div>
        </div>

        {suggestions.suggested_prompts[0] && (
          <button
            type="button"
            onClick={() => onAskGenie(suggestions.suggested_prompts[0])}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-brand-gradient px-3 py-2 text-xs font-bold text-white shadow-xs transition hover:brightness-105"
          >
            <GenieIcon className="h-3.5 w-3.5" /> Ask Genie for picks
          </button>
        )}
      </div>

      {suggestions.suggested_cuisines.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-1.5">
          <span className="text-[10.5px] font-bold uppercase tracking-wider text-stone-400">
            Best right now:
          </span>
          {suggestions.suggested_cuisines.map((cuisine) => {
            const active = activeCuisine === cuisine;
            return (
              <button
                key={cuisine}
                type="button"
                onClick={() => onSelectCuisine(cuisine)}
                className={`rounded-full px-2.5 py-1 text-[11px] font-bold transition ${
                  active
                    ? "bg-brand-600 text-white"
                    : "bg-white text-stone-700 ring-1 ring-stone-200/80 hover:border-brand-300 hover:bg-brand-50 dark:bg-white/[0.06] dark:text-stone-200 dark:ring-white/10 dark:hover:bg-white/10"
                }`}
              >
                {cuisine}
              </button>
            );
          })}
        </div>
      )}

      {suggestions.suggested_dishes.length > 0 && (
        <div className="mt-3.5 grid gap-2.5 sm:grid-cols-3">
          {suggestions.suggested_dishes.slice(0, 3).map((dish) => (
            <div
              key={dish.dish_id}
              className="flex flex-col justify-between gap-2.5 rounded-2xl border border-stone-200/80 bg-white/90 p-3 text-xs shadow-2xs dark:border-white/10 dark:bg-white/[0.04]"
            >
              <div className="flex items-start gap-2.5">
                <DishImage
                  src={dish.image_url}
                  alt={dish.dish_name}
                  cuisine={dish.cuisine}
                  className="h-12 w-14 shrink-0 rounded-xl ring-1 ring-stone-200/70 dark:ring-white/10"
                  emojiClassName="text-lg"
                />
                <div className="min-w-0 flex-1">
                  <div className="flex items-start justify-between gap-1.5">
                    <div className="flex min-w-0 items-center gap-1.5">
                      <VegMark type={dish.veg_type} className="h-3.5 w-3.5 shrink-0 [&>span]:h-1.5 [&>span]:w-1.5" />
                      <span className="truncate font-bold text-stone-900 dark:text-white">
                        {dish.dish_name}
                      </span>
                    </div>
                    <span className="shrink-0 font-extrabold tabular-nums text-stone-900 dark:text-white">
                      {formatINR(dish.price)}
                    </span>
                  </div>
                  <p className="mt-0.5 truncate text-[11px] text-stone-500 dark:text-stone-400">
                    {dish.restaurant_name} · ~{dish.eta_minutes}m
                  </p>
                </div>
              </div>
              <div className="flex items-center justify-between gap-2 pt-0.5">
                <span className="truncate rounded-md bg-brand-50 px-1.5 py-0.5 text-[10px] font-semibold text-brand-700 dark:bg-brand-500/15 dark:text-brand-300">
                  {dish.reason_tag}
                </span>
                <button
                  type="button"
                  disabled={addingId === dish.dish_id}
                  onClick={() => void handleQuickAdd(dish)}
                  className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-stone-900 px-2 py-1 text-[10.5px] font-bold text-white transition hover:bg-brand-600 disabled:opacity-50 dark:bg-white dark:text-stone-900 dark:hover:bg-brand-400"
                >
                  <Plus className="h-3 w-3" /> Add
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
