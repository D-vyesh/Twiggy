import { Clock, Flame, IndianRupee, Leaf, Search, ShieldCheck, Sparkles, Star, Store, X } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "../lib/cn";
import { cuisineVisual } from "../lib/format";
import { CITIES, CUISINES } from "../lib/types";
import { Input, Select } from "../components/ui/Field";

export interface ExploreFilterState {
  query: string;
  city: string;
  cuisine: string | null;
  vegOnly: boolean;
  jainOnly: boolean;
  spicyOnly: boolean;
  topRated: boolean;
  fast: boolean;
  budget: boolean;
  showClosed: boolean;
  safeOnly: boolean;
}

interface FilterBarProps {
  value: ExploreFilterState;
  onChange: (next: ExploreFilterState) => void;
}

function TogglePill({ active, onClick, icon, children }: { active: boolean; onClick: () => void; icon: ReactNode; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={cn(
        "inline-flex shrink-0 items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-semibold transition-all",
        active
          ? "border-stone-900 bg-stone-900 text-white shadow-sm dark:border-white dark:bg-white dark:text-stone-900"
          : "border-stone-200 bg-white text-stone-600 hover:border-stone-300 hover:text-stone-900 dark:border-white/10 dark:bg-white/[0.03] dark:text-stone-300 dark:hover:bg-white/[0.06]"
      )}
    >
      {icon}
      {children}
      {active && <X className="h-3 w-3 opacity-70" />}
    </button>
  );
}

export function FilterBar({ value, onChange }: FilterBarProps) {
  const set = <K extends keyof ExploreFilterState>(key: K, v: ExploreFilterState[K]) => onChange({ ...value, [key]: v });

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row">
        <div className="flex-1">
          <Input
            value={value.query}
            onChange={(e) => set("query", e.target.value)}
            placeholder="Search dishes or restaurants: biryani, dosa, paneer…"
            leftIcon={<Search className="h-4 w-4" />}
            aria-label="Search restaurants and dishes"
            rightSlot={
              value.query ? (
                <button
                  type="button"
                  onClick={() => set("query", "")}
                  aria-label="Clear search"
                  className="rounded-lg p-1.5 text-stone-400 hover:bg-stone-100 hover:text-stone-700 dark:hover:bg-white/10"
                >
                  <X className="h-4 w-4" />
                </button>
              ) : undefined
            }
          />
        </div>
        <div className="sm:w-44">
          <Select value={value.city} onChange={(e) => set("city", e.target.value)} aria-label="City">
            {CITIES.map((c) => (
              <option key={c} value={c}>
                📍 {c}
              </option>
            ))}
          </Select>
        </div>
      </div>

      {/* Cuisine chips */}
      <div className="no-scrollbar -mx-1 flex gap-2 overflow-x-auto px-1 pb-1">
        <button
          type="button"
          onClick={() => set("cuisine", null)}
          className={cn(
            "flex shrink-0 flex-col items-center gap-1.5 rounded-2xl border px-3.5 py-2.5 text-xs font-semibold transition-all",
            value.cuisine === null
              ? "border-brand-300 bg-brand-50 text-brand-700 shadow-[0_0_0_3px_rgba(249,115,22,0.1)] dark:border-brand-500/40 dark:bg-brand-500/10 dark:text-brand-300"
              : "border-stone-200 bg-white text-stone-600 hover:border-stone-300 dark:border-white/10 dark:bg-white/[0.03] dark:text-stone-300"
          )}
        >
          <span className="text-xl leading-none">🍽️</span>
          All
        </button>
        {CUISINES.map((c) => {
          const active = value.cuisine === c;
          return (
            <button
              key={c}
              type="button"
              onClick={() => set("cuisine", active ? null : c)}
              className={cn(
                "flex shrink-0 flex-col items-center gap-1.5 rounded-2xl border px-3.5 py-2.5 text-xs font-semibold transition-all",
                active
                  ? "border-brand-300 bg-brand-50 text-brand-700 shadow-[0_0_0_3px_rgba(249,115,22,0.1)] dark:border-brand-500/40 dark:bg-brand-500/10 dark:text-brand-300"
                  : "border-stone-200 bg-white text-stone-600 hover:-translate-y-0.5 hover:border-stone-300 dark:border-white/10 dark:bg-white/[0.03] dark:text-stone-300"
              )}
            >
              <span className="text-xl leading-none">{cuisineVisual(c).emoji}</span>
              <span className="whitespace-nowrap">{c}</span>
            </button>
          );
        })}
      </div>

      <div className="no-scrollbar -mx-1 flex items-center gap-2 overflow-x-auto px-1">
        <TogglePill active={value.safeOnly} onClick={() => set("safeOnly", !value.safeOnly)} icon={<ShieldCheck className="h-3.5 w-3.5" />}>
          Safe for me
        </TogglePill>
        <TogglePill active={value.vegOnly} onClick={() => set("vegOnly", !value.vegOnly)} icon={<Leaf className="h-3.5 w-3.5" />}>
          Pure veg
        </TogglePill>
        <TogglePill active={value.jainOnly} onClick={() => set("jainOnly", !value.jainOnly)} icon={<Sparkles className="h-3.5 w-3.5" />}>
          Jain
        </TogglePill>
        <TogglePill active={value.spicyOnly} onClick={() => set("spicyOnly", !value.spicyOnly)} icon={<Flame className="h-3.5 w-3.5" />}>
          Spicy
        </TogglePill>
        <TogglePill active={value.topRated} onClick={() => set("topRated", !value.topRated)} icon={<Star className="h-3.5 w-3.5" />}>
          Rating 4.0+
        </TogglePill>
        <TogglePill active={value.fast} onClick={() => set("fast", !value.fast)} icon={<Clock className="h-3.5 w-3.5" />}>
          Under 30 min
        </TogglePill>
        <TogglePill active={value.budget} onClick={() => set("budget", !value.budget)} icon={<IndianRupee className="h-3.5 w-3.5" />}>
          Under ₹300
        </TogglePill>
        <TogglePill active={value.showClosed} onClick={() => set("showClosed", !value.showClosed)} icon={<Store className="h-3.5 w-3.5" />}>
          Show closed
        </TogglePill>
      </div>
    </div>
  );
}
