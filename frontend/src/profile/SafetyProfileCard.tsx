import { Ban, Flame, HeartPulse, IndianRupee, MapPin, Pencil, ShieldCheck, Utensils } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { formatINR } from "../lib/format";
import {
  allergenLabel,
  DIET_OPTIONS,
  healthConditionLabel,
  spiceLabel,
} from "../lib/types";
import { Badge } from "../components/ui/Badge";
import { DietIcon } from "./Pickers";

export function SafetyProfileCard({ onEdit }: { onEdit: () => void }) {
  const { user } = useAuth();
  if (!user) return null;

  const dietMeta = DIET_OPTIONS.find((d) => d.value === user.diet);
  const customAllergens = user.custom_allergens ?? [];
  const healthConditions = user.health_conditions ?? [];
  const favoriteCuisines = user.favorite_cuisines ?? [];

  return (
    <section className="card p-5">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600 dark:bg-emerald-500/15 dark:text-emerald-300">
            <ShieldCheck className="h-4 w-4" />
          </span>
          <div>
            <h2 className="text-sm font-extrabold text-stone-900 dark:text-white">Safety Guardrails</h2>
            <p className="text-[11px] text-stone-500 dark:text-stone-400">Enforced in code on every call</p>
          </div>
        </div>
        <button
          type="button"
          onClick={onEdit}
          className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-bold text-brand-600 transition hover:bg-brand-50 dark:text-brand-400 dark:hover:bg-brand-500/10"
        >
          <Pencil className="h-3 w-3" /> Edit
        </button>
      </div>

      <div className="mt-4 space-y-3 text-xs">
        <div className="flex items-center justify-between rounded-2xl bg-stone-50 px-3 py-2.5 dark:bg-white/[0.04]">
          <div className="flex items-center gap-2.5">
            <DietIcon diet={user.diet} className="h-7 w-7 rounded-lg" />
            <div>
              <div className="font-bold text-stone-900 dark:text-white">{dietMeta?.label ?? user.diet}</div>
              <div className="text-[11px] text-stone-500 dark:text-stone-400">{dietMeta?.description}</div>
            </div>
          </div>
          <span className="inline-flex items-center gap-0.5 rounded-lg bg-white px-2 py-1 font-bold text-stone-800 shadow-2xs dark:bg-white/10 dark:text-stone-100">
            <IndianRupee className="h-3 w-3 text-brand-500" />
            {formatINR(user.default_budget).replace("₹", "")}
          </span>
        </div>

        <div className="flex items-start gap-2 text-stone-600 dark:text-stone-300">
          <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand-500" />
          <div className="min-w-0">
            <span className="font-semibold text-stone-900 dark:text-white">{user.city}</span>
            <span className="text-stone-400"> · </span>
            <span className="line-clamp-1 text-stone-500 dark:text-stone-400">{user.address}</span>
          </div>
        </div>

        <div>
          <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-stone-400">
            <Ban className="h-3 w-3 text-red-500" /> Blocked allergens
          </div>
          {user.allergens.length > 0 || customAllergens.length > 0 ? (
            <div className="flex flex-wrap gap-1.5">
              {user.allergens.map((a) => (
                <Badge key={a} tone="danger">
                  ✕ {allergenLabel(a)}
                </Badge>
              ))}
              {customAllergens.map((a) => (
                <Badge key={`custom-${a}`} tone="danger">
                  ✕ {a}
                </Badge>
              ))}
            </div>
          ) : (
            <p className="text-xs text-stone-400 dark:text-stone-500">
              None configured — click Edit to block allergens.
            </p>
          )}
        </div>

        {healthConditions.length > 0 && (
          <div>
            <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-stone-400">
              <HeartPulse className="h-3 w-3 text-violet-500" /> Health &amp; wellness
            </div>
            <div className="flex flex-wrap gap-1.5">
              {healthConditions.map((h) => (
                <Badge key={h} tone="info">
                  {healthConditionLabel(h)}
                </Badge>
              ))}
            </div>
          </div>
        )}

        {(user.spice_preference || favoriteCuisines.length > 0) && (
          <div className="flex flex-wrap items-center gap-1.5 border-t border-stone-200/70 pt-2.5 dark:border-white/[0.06]">
            {user.spice_preference && (
              <span className="inline-flex items-center gap-1 rounded-full bg-orange-50 px-2.5 py-0.5 text-[11px] font-semibold text-orange-700 dark:bg-orange-500/15 dark:text-orange-200">
                <Flame className="h-3 w-3" /> {spiceLabel(user.spice_preference)}
              </span>
            )}
            {favoriteCuisines.slice(0, 3).map((c) => (
              <span
                key={c}
                className="inline-flex items-center gap-1 rounded-full bg-stone-100 px-2.5 py-0.5 text-[11px] font-semibold text-stone-700 dark:bg-white/10 dark:text-stone-200"
              >
                <Utensils className="h-2.5 w-2.5 text-brand-500" /> {c}
              </span>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
