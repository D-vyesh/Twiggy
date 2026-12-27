import { useState, type KeyboardEvent, type ReactNode } from "react";
import { Check, Drumstick, Egg, Flame, Flower2, HeartPulse, Leaf, Plus, X } from "lucide-react";
import { cn } from "../lib/cn";
import {
  ALLERGEN_OPTIONS,
  CUISINES,
  DIET_OPTIONS,
  HEALTH_CONDITION_OPTIONS,
  SPICE_PREFERENCE_OPTIONS,
  type DietType,
  type SpicePreference,
} from "../lib/types";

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

export function DietPicker({
  value,
  onChange,
}: {
  value: DietType | null;
  onChange: (d: DietType) => void;
}) {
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

export function HealthConditionPicker({
  value,
  onChange,
  onAutoLinkAllergen,
  compact = false,
}: {
  value: string[];
  onChange: (next: string[]) => void;
  onAutoLinkAllergen?: (allergen: string) => void;
  compact?: boolean;
}) {
  const toggle = (code: string, autoAllergen?: string) => {
    const exists = value.includes(code);
    const next = exists ? value.filter((v) => v !== code) : [...value, code];
    onChange(next);
    if (!exists && autoAllergen && onAutoLinkAllergen) {
      onAutoLinkAllergen(autoAllergen);
    }
  };

  if (compact) {
    return (
      <div className="flex flex-wrap gap-1.5">
        {HEALTH_CONDITION_OPTIONS.map((opt) => {
          const active = value.includes(opt.value);
          return (
            <button
              key={opt.value}
              type="button"
              aria-pressed={active}
              onClick={() => toggle(opt.value, opt.autoAllergen)}
              title={opt.hint}
              className={cn(
                "inline-flex items-center gap-1 rounded-full border px-3 py-1.5 text-xs font-semibold transition-all",
                active
                  ? "border-violet-300 bg-violet-50 text-violet-700 dark:border-violet-500/40 dark:bg-violet-500/15 dark:text-violet-200"
                  : "border-stone-200 bg-white text-stone-600 hover:border-stone-300 hover:bg-stone-50 dark:border-white/10 dark:bg-white/[0.02] dark:text-stone-300 dark:hover:bg-white/[0.06]"
              )}
            >
              {active ? <Check className="h-3 w-3" strokeWidth={3} /> : <HeartPulse className="h-3 w-3 opacity-60" />}
              {opt.label}
            </button>
          );
        })}
      </div>
    );
  }

  return (
    <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
      {HEALTH_CONDITION_OPTIONS.map((opt) => {
        const active = value.includes(opt.value);
        return (
          <button
            key={opt.value}
            type="button"
            aria-pressed={active}
            onClick={() => toggle(opt.value, opt.autoAllergen)}
            className={cn(
              "relative flex flex-col rounded-2xl border p-3 text-left transition-all",
              active
                ? "border-violet-400 bg-violet-50/75 shadow-[0_0_0_3px_rgba(139,92,246,0.12)] dark:border-violet-500/50 dark:bg-violet-500/15"
                : "border-stone-200 bg-white hover:border-stone-300 hover:bg-stone-50 dark:border-white/10 dark:bg-white/[0.02] dark:hover:bg-white/[0.05]"
            )}
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-[12.5px] font-bold text-stone-900 dark:text-white">{opt.label}</span>
              {active && (
                <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-violet-600 text-white">
                  <Check className="h-2.5 w-2.5" strokeWidth={3} />
                </span>
              )}
            </div>
            <span className="mt-0.5 text-[11px] text-stone-500 dark:text-stone-400">{opt.hint}</span>
          </button>
        );
      })}
    </div>
  );
}

export function CuisinePicker({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  const toggle = (item: string) =>
    onChange(value.includes(item) ? value.filter((v) => v !== item) : [...value, item]);

  return (
    <div className="flex flex-wrap gap-1.5">
      {CUISINES.map((cuisine) => {
        const active = value.includes(cuisine);
        return (
          <button
            key={cuisine}
            type="button"
            aria-pressed={active}
            onClick={() => toggle(cuisine)}
            className={cn(
              "inline-flex items-center gap-1 rounded-full border px-3 py-1.5 text-xs font-semibold transition-all",
              active
                ? "border-brand-400 bg-brand-50 text-brand-700 dark:border-brand-500/50 dark:bg-brand-500/15 dark:text-brand-200"
                : "border-stone-200 bg-white text-stone-600 hover:border-stone-300 hover:bg-stone-50 dark:border-white/10 dark:bg-white/[0.02] dark:text-stone-300 dark:hover:bg-white/[0.06]"
            )}
          >
            {active ? <Check className="h-3 w-3" strokeWidth={3} /> : <Plus className="h-3 w-3" />}
            {cuisine}
          </button>
        );
      })}
    </div>
  );
}

export function SpicePicker({
  value,
  onChange,
}: {
  value: SpicePreference | null;
  onChange: (next: SpicePreference | null) => void;
}) {
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      {SPICE_PREFERENCE_OPTIONS.map((opt) => {
        const active = value === opt.value;
        return (
          <button
            key={opt.value}
            type="button"
            aria-pressed={active}
            onClick={() => onChange(active ? null : opt.value)}
            className={cn(
              "flex flex-col items-start rounded-2xl border p-2.5 text-left transition-all",
              active
                ? "border-chili-400 bg-orange-50/80 shadow-[0_0_0_3px_rgba(249,115,22,0.12)] dark:border-chili-500/50 dark:bg-chili-500/15"
                : "border-stone-200 bg-white hover:border-stone-300 hover:bg-stone-50 dark:border-white/10 dark:bg-white/[0.02] dark:hover:bg-white/[0.05]"
            )}
          >
            <div className="flex items-center gap-0.5">
              {Array.from({ length: Math.min(3, Math.ceil(opt.level / 2) + (opt.value === "extra_spicy" ? 1 : 0)) }).map((_, i) => (
                <Flame
                  key={i}
                  className={cn("h-3.5 w-3.5 fill-current", active ? "text-chili-500" : "text-orange-400/70")}
                />
              ))}
            </div>
            <span className="mt-1 text-xs font-bold text-stone-900 dark:text-white">{opt.label}</span>
            <span className="text-[10.5px] text-stone-500 dark:text-stone-400">{opt.description}</span>
          </button>
        );
      })}
    </div>
  );
}

export function TagListInput({
  value,
  onChange,
  placeholder,
  suggestions = [],
  tone = "neutral",
}: {
  value: string[];
  onChange: (next: string[]) => void;
  placeholder: string;
  suggestions?: string[];
  tone?: "danger" | "neutral";
}) {
  const [draft, setDraft] = useState("");

  const addTag = (raw: string) => {
    const parts = raw
      .split(",")
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean);
    if (parts.length === 0) return;
    const next = [...value];
    for (const part of parts) {
      if (!next.includes(part)) next.push(part);
    }
    onChange(next);
    setDraft("");
  };

  const removeTag = (tag: string) => onChange(value.filter((t) => t !== tag));

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault();
      addTag(draft);
    } else if (e.key === "Backspace" && !draft && value.length > 0) {
      removeTag(value[value.length - 1]);
    }
  };

  const chipClass =
    tone === "danger"
      ? "border-red-200 bg-red-50 text-red-700 dark:border-red-500/35 dark:bg-red-500/15 dark:text-red-200"
      : "border-stone-200 bg-stone-100 text-stone-700 dark:border-white/15 dark:bg-white/10 dark:text-stone-200";

  const remainingSuggestions = suggestions.filter((s) => !value.includes(s.toLowerCase()));

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-1.5 rounded-xl border border-stone-200 bg-white px-2.5 py-2 focus-within:border-brand-400 focus-within:ring-4 focus-within:ring-brand-500/15 dark:border-white/10 dark:bg-white/[0.04]">
        {value.map((tag) => (
          <span
            key={tag}
            className={cn(
              "inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-semibold capitalize",
              chipClass
            )}
          >
            {tag}
            <button
              type="button"
              onClick={() => removeTag(tag)}
              aria-label={`Remove ${tag}`}
              className="rounded-full p-0.5 hover:bg-black/10 dark:hover:bg-white/15"
            >
              <X className="h-3 w-3" />
            </button>
          </span>
        ))}
        <input
          type="text"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={onKeyDown}
          onBlur={() => {
            if (draft.trim()) addTag(draft);
          }}
          placeholder={placeholder}
          className="min-w-[140px] flex-1 bg-transparent px-1 py-0.5 text-xs text-stone-900 placeholder:text-stone-400 focus:outline-none dark:text-stone-100 dark:placeholder:text-stone-500"
        />
      </div>
      {remainingSuggestions.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[10.5px] font-semibold text-stone-400">Quick add:</span>
          {remainingSuggestions.slice(0, 6).map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => addTag(s)}
              className="rounded-full border border-dashed border-stone-300 px-2 py-0.5 text-[11px] font-medium text-stone-500 transition hover:border-brand-400 hover:text-brand-600 dark:border-white/15 dark:text-stone-400 dark:hover:border-brand-500/50 dark:hover:text-brand-300"
            >
              + {s}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
