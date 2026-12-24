import { Ban, IndianRupee, MapPin, Pencil, ShieldCheck } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { formatINR } from "../lib/format";
import { allergenLabel, DIET_OPTIONS } from "../lib/types";
import { Badge } from "../components/ui/Badge";
import { DietIcon } from "./Pickers";

export function SafetyProfileCard({ onEdit }: { onEdit: () => void }) {
  const { user } = useAuth();
  if (!user) return null;

  const dietMeta = DIET_OPTIONS.find((d) => d.value === user.diet);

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
          {user.allergens.length > 0 ? (
            <div className="flex flex-wrap gap-1.5">
              {user.allergens.map((a) => (
                <Badge key={a} tone="danger">
                  ✕ {allergenLabel(a)}
                </Badge>
              ))}
            </div>
          ) : (
            <p className="text-xs text-stone-400 dark:text-stone-500">
              None configured — click Edit to block allergens.
            </p>
          )}
        </div>
      </div>
    </section>
  );
}
