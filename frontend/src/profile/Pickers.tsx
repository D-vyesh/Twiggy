import { Check, Drumstick, Egg, Flower2, Leaf, Plus } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "../lib/cn";
import { ALLERGEN_OPTIONS, DIET_OPTIONS, type DietType } from "../lib/types";

const DIET_ICONS: Record<DietType, ReactNode> = {
  veg: <Leaf className="h-4 w-4" />,
  jain: <Flower2 className="h-4 w-4" />,
  eggetarian: <Egg className="h-4 w-4" />,
  nonveg: <Drumstick className="h-4 w-4" />,
};

const DIET_TINTS: Record<DietType, string> = {
  veg: "text-emerald-600 bg-emerald-50 dark:bg-emerald-500/10 dark:text-emerald-300",
  jain: "text-teal-600 bg-teal-50 dark:bg-teal-500/10 dark:text-teal-300",
  eggetarian: "text-amber-600 bg-amber-50 dark:bg-amber-500/10 dark:text-amber-300",
  nonveg: "text-red-600 bg-red-50 dark:bg-red-500/10 dark:text-red-300",
};

export function DietIcon({ diet, className }: { diet: DietType; className?: string }) {
  return (
    <span className={cn("inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-xl", DIET_TINTS[diet], className)}>
      {DIET_ICONS[diet]}
    </span>
  );
}

export function DietPicker({ value, onChange }: { value: DietType; onChange: (d: DietType) => void }) {
  return (
    <div className="grid grid-cols-2 gap-2" role="radiogroup" aria-label="Dietary preference">
      {DIET_OPTIONS.map((opt) => {
        const active = value === opt.value;
        return (
          <button
            key={opt.value}
            type="button"
            role="radio"
            aria-checked={active}
            onClick={() => onChange(opt.value)}
            className={cn(
              "group relative flex items-center gap-2.5 rounded-2xl border p-2.5 text-left transition-all",
              active
                ? "border-brand-400 bg-brand-50/70 shadow-[0_0_0_3px_rgba(249,115,22,0.12)] dark:border-brand-500/60 dark:bg-brand-500/10"
                : "border-stone-200 bg-white hover:border-stone-300 hover:bg-stone-50 dark:border-white/10 dark:bg-white/[0.02] dark:hover:bg-white/[0.05]"
            )}
          >
            <DietIcon diet={opt.value} />
            <span className="min-w-0">
              <span className="block text-[13px] font-semibold text-stone-900 dark:text-white">{opt.label}</span>
              <span className="block truncate text-[11px] text-stone-500 dark:text-stone-400">{opt.description}</span>
            </span>
            {active && (
              <span className="absolute right-2 top-2 flex h-4 w-4 items-center justify-center rounded-full bg-brand-500 text-white">
                <Check className="h-3 w-3" strokeWidth={3} />
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}

export function AllergenPicker({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  const toggle = (item: string) =>
    onChange(value.includes(item) ? value.filter((v) => v !== item) : [...value, item]);
  return (
    <div className="flex flex-wrap gap-1.5">
      {ALLERGEN_OPTIONS.map((item) => {
        const active = value.includes(item.value);
        return (
          <button
            key={item.value}
            type="button"
            aria-pressed={active}
            onClick={() => toggle(item.value)}
            className={cn(
              "inline-flex items-center gap-1 rounded-full border px-3 py-1.5 text-xs font-semibold transition-all",
              active
                ? "border-red-300 bg-red-50 text-red-700 dark:border-red-500/40 dark:bg-red-500/10 dark:text-red-300"
                : "border-stone-200 bg-white text-stone-600 hover:border-stone-300 hover:bg-stone-50 dark:border-white/10 dark:bg-white/[0.02] dark:text-stone-300 dark:hover:bg-white/[0.06]"
            )}
          >
            {active ? <Check className="h-3 w-3" strokeWidth={3} /> : <Plus className="h-3 w-3" />}
            {item.label}
          </button>
        );
      })}
    </div>
  );
}
