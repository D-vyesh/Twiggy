import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Ban, Clock, Lock, MapPin, Plus, Search, ShieldCheck, Star, ZoomIn } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useCart } from "../context/CartContext";
import { fetchMenu } from "../lib/api";
import { cn } from "../lib/cn";
import { formatINR, priceBand } from "../lib/format";
import { allergenLabel, type Dish, type Menu } from "../lib/types";
import { EmptyState, Skeleton } from "../components/ui/Feedback";
import { Input } from "../components/ui/Field";
import { DishImage, Rating, SpiceMeter, VegMark } from "../components/ui/Food";
import { CloseButton, Drawer, Modal } from "../components/ui/Modal";
import { QuantityStepper } from "../components/ui/Stepper";

function blockReason(dish: Dish): string | null {
  if (dish.safe_for_user) return null;
  if (dish.allergen_conflicts.length > 0) {
    return `Contains ${dish.allergen_conflicts.map(allergenLabel).join(", ").toLowerCase()}`;
  }
  if (!dish.diet_compatible) {
    return dish.veg_type === "egg" ? "Contains egg: not in your diet" : dish.veg_type === "nonveg" ? "Non-veg: not in your diet" : "Not Jain-friendly";
  }
  return "Not available for your profile";
}

export function MenuDrawer({ restaurantId, onClose }: { restaurantId: string | null; onClose: () => void }) {
  const { token } = useAuth();
  const { quantityOf, add, setQuantity, pending } = useCart();
  const [menu, setMenu] = useState<Menu | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [safeOnly, setSafeOnly] = useState(false);
  const [zoomedDish, setZoomedDish] = useState<Dish | null>(null);

  useEffect(() => {
    if (!restaurantId || !token) return;
    let active = true;
    setLoading(true);
    setError(null);
    setMenu(null);
    setQuery("");
    setZoomedDish(null);
    fetchMenu(token, restaurantId)
      .then((m) => active && setMenu(m))
      .catch((err: unknown) => active && setError(err instanceof Error ? err.message : "Could not load menu"))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [restaurantId, token]);

  const dishes = useMemo(() => {
    if (!menu) return [];
    const q = query.trim().toLowerCase();
    return menu.dishes
      .filter((d) => (!safeOnly || d.safe_for_user) && (!q || d.name.toLowerCase().includes(q)))
      .sort((a, b) => Number(b.safe_for_user) - Number(a.safe_for_user) || b.rating - a.rating);
  }, [menu, query, safeOnly]);

  const blockedCount = menu ? menu.dishes.filter((d) => !d.safe_for_user).length : 0;
  const r = menu?.restaurant;
  const headerCoverSrc =
    menu?.dishes.find((d) => d.safe_for_user && d.image_url)?.image_url || r?.image_url;

  return (
    <>
    <Drawer open={restaurantId !== null} onClose={onClose} labelledBy="menu-title" className="sm:max-w-xl">
      {/* Header */}
      <div className="relative shrink-0 overflow-hidden bg-stone-900 px-6 pb-5 pt-5 text-white">
        {r && (
          <div className="pointer-events-none absolute inset-0">
            <DishImage
              src={headerCoverSrc}
              alt={r.name}
              cuisine={r.cuisine}
              priority
              className="h-full w-full"
              emojiClassName="text-[96px] opacity-80"
            />
          </div>
        )}
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/80 via-black/45 to-black/25" />
        <CloseButton onClick={onClose} className="absolute right-3 top-3 z-10 bg-black/35 text-white backdrop-blur hover:bg-black/55 hover:text-white" label="Close menu" />
        <div className="relative pt-14">
          {r ? (
            <>
              <h2 id="menu-title" className="pr-16 text-2xl font-extrabold drop-shadow">{r.name}</h2>
              <p className="mt-1 text-sm text-white/90">
                {r.cuisine} · {priceBand(r.price_band)} · {r.city}
              </p>
              <div className="mt-3 flex flex-wrap items-center gap-2 text-xs font-semibold">
                <span className="inline-flex items-center gap-1 rounded-full bg-white/95 px-2.5 py-1 text-stone-900">
                  <Star className="h-3 w-3 fill-amber-400 text-amber-400" /> {r.rating.toFixed(1)}
                </span>
                <span className="inline-flex items-center gap-1 rounded-full bg-white/20 px-2.5 py-1 backdrop-blur">
                  <Clock className="h-3 w-3" /> {r.estimated_eta_minutes} min
                </span>
                <span className="inline-flex items-center gap-1 rounded-full bg-white/20 px-2.5 py-1 backdrop-blur">
                  <MapPin className="h-3 w-3" /> {r.distance_km.toFixed(1)} km
                </span>
                <span className={cn("inline-flex items-center gap-1 rounded-full px-2.5 py-1", r.is_open ? "bg-emerald-500 text-white" : "bg-stone-900/70 text-white")}>
                  {r.is_open ? "Open now" : `Closed · ${r.open_hours}`}
                </span>
              </div>
            </>
          ) : (
            <div className="space-y-2">
              <div className="h-7 w-2/3 rounded-lg bg-white/30" />
              <div className="h-4 w-1/3 rounded-lg bg-white/25" />
            </div>
          )}
        </div>
      </div>

      {r && !r.is_open && (
        <div className="flex items-center gap-2 border-b border-amber-200 bg-amber-50 px-6 py-2.5 text-xs font-semibold text-amber-800 dark:border-amber-500/20 dark:bg-amber-500/10 dark:text-amber-300">
          <Lock className="h-3.5 w-3.5" /> This restaurant is closed now, so ordering is disabled. Open hours: {r.open_hours}
        </div>
      )}

      {/* Toolbar */}
      <div className="shrink-0 space-y-3 border-b border-stone-100 px-6 py-4 dark:border-white/[0.06]">
        <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search this menu" leftIcon={<Search className="h-4 w-4" />} aria-label="Search menu" />
        <div className="flex items-center justify-between gap-2 text-xs">
          <span className="inline-flex items-center gap-1.5 font-medium text-stone-500 dark:text-stone-400">
            <ShieldCheck className="h-4 w-4 text-emerald-500" />
            {menu ? (
              blockedCount > 0 ? (
                <span>
                  <strong className="text-stone-800 dark:text-stone-200">{blockedCount}</strong> dishes blocked by your guardrails
                </span>
              ) : (
                "Every dish here is safe for you"
              )
            ) : (
              "Checking guardrails…"
            )}
          </span>
          {blockedCount > 0 && (
            <label className="inline-flex cursor-pointer select-none items-center gap-2 font-semibold text-stone-700 dark:text-stone-300">
              Safe only
              <button
                type="button"
                role="switch"
                aria-checked={safeOnly}
                onClick={() => setSafeOnly((s) => !s)}
                className={cn("relative h-5 w-9 rounded-full transition", safeOnly ? "bg-brand-500" : "bg-stone-300 dark:bg-white/15")}
              >
                <span className={cn("absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition-all", safeOnly ? "left-[18px]" : "left-0.5")} />
              </button>
            </label>
          )}
        </div>
      </div>

      {/* Dishes */}
      <div className="flex-1 overflow-y-auto px-3 py-3 sm:px-4">
        {error ? (
          <EmptyState icon={<AlertTriangle className="h-7 w-7" />} title="Couldn't load the menu" description={error} />
        ) : loading || !menu ? (
          <div className="space-y-3 p-2">
            {Array.from({ length: 6 }).map((_, i) => (
              <div key={i} className="flex gap-3">
                <div className="flex-1 space-y-2">
                  <Skeleton className="h-4 w-1/2" />
                  <Skeleton className="h-3 w-1/3" />
                  <Skeleton className="h-3 w-1/4" />
                </div>
                <Skeleton className="h-9 w-20" />
              </div>
            ))}
          </div>
        ) : dishes.length === 0 ? (
          <EmptyState icon={<Search className="h-7 w-7" />} title="No dishes found" description="Try a different search." />
        ) : (
          <ul className="divide-y divide-stone-100 dark:divide-white/[0.05]">
            {dishes.map((dish) => {
              const reason = blockReason(dish);
              const qty = quantityOf(dish.id);
              const isPending = Boolean(pending[dish.id]);
              const disabled = Boolean(reason) || !r?.is_open;
              return (
                <li key={dish.id} className={cn("flex items-start gap-3.5 rounded-2xl px-3 py-3.5 transition", !reason && "hover:bg-stone-50 dark:hover:bg-white/[0.03]", reason && "opacity-65")}>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <VegMark type={dish.veg_type} />
                      <h3 className={cn("truncate text-sm font-bold text-stone-900 dark:text-white", reason && "line-through decoration-stone-400/70")}>{dish.name}</h3>
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-stone-500 dark:text-stone-400">
                      <span className="font-bold text-stone-900 dark:text-stone-100">{formatINR(dish.price)}</span>
                      <Rating value={dish.rating} />
                      <SpiceMeter level={dish.spice_level} />
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3 w-3" />
                        {dish.eta_minutes} min
                      </span>
                      {dish.jain_friendly && <span className="font-semibold text-teal-600 dark:text-teal-400">Jain ✓</span>}
                    </div>
                    {dish.allergens.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1">
                        {dish.allergens.map((a) => {
                          const conflict = dish.allergen_conflicts.includes(a);
                          return (
                            <span
                              key={a}
                              className={cn(
                                "rounded-md px-1.5 py-0.5 text-[10px] font-semibold",
                                conflict
                                  ? "bg-red-100 text-red-700 dark:bg-red-500/15 dark:text-red-300"
                                  : "bg-stone-100 text-stone-500 dark:bg-white/[0.06] dark:text-stone-400"
                              )}
                            >
                              {allergenLabel(a)}
                            </span>
                          );
                        })}
                      </div>
                    )}
                    {reason && (
                      <p className="mt-2 inline-flex items-center gap-1 rounded-lg bg-red-50 px-2 py-1 text-[11px] font-semibold text-red-700 dark:bg-red-500/10 dark:text-red-300">
                        <Ban className="h-3 w-3" /> Blocked: {reason}
                      </p>
                    )}
                  </div>
                  <div className="flex shrink-0 flex-col items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setZoomedDish(dish)}
                      aria-label={`View photo of ${dish.name}`}
                      className="group/img relative h-20 w-24 overflow-hidden rounded-2xl ring-1 ring-stone-200/80 shadow-xs transition hover:ring-brand-400 dark:ring-white/10"
                    >
                      <DishImage
                        src={dish.image_url}
                        alt={dish.name}
                        cuisine={r?.cuisine}
                        className={cn("h-full w-full", reason && "grayscale-[45%]")}
                        imgClassName="transition-transform duration-300 group-hover/img:scale-105"
                        emojiClassName="text-2xl"
                      />
                      <span className="pointer-events-none absolute bottom-1 right-1 flex h-5 w-5 items-center justify-center rounded-full bg-black/55 text-white opacity-0 transition group-hover/img:opacity-100">
                        <ZoomIn className="h-3 w-3" />
                      </span>
                    </button>
                    {qty > 0 && !disabled ? (
                      <QuantityStepper quantity={qty} loading={isPending} onChange={(n) => setQuantity(dish.id, n)} size="sm" />
                    ) : (
                      <button
                        type="button"
                        disabled={disabled || isPending}
                        onClick={() => add(dish.id, dish.name)}
                        className={cn(
                          "inline-flex h-8 w-24 items-center justify-center gap-1 rounded-xl border px-3 text-xs font-extrabold uppercase tracking-wide transition-all",
                          disabled
                            ? "cursor-not-allowed border-stone-200 bg-stone-50 text-stone-400 dark:border-white/10 dark:bg-white/[0.03]"
                            : "border-brand-200 bg-white text-brand-600 shadow-[0_4px_12px_-6px_rgba(234,88,12,0.45)] hover:-translate-y-0.5 hover:bg-brand-50 dark:border-brand-500/30 dark:bg-night-700 dark:text-brand-300"
                        )}
                      >
                        {isPending ? (
                          <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-brand-500 border-t-transparent" />
                        ) : disabled ? (
                          <Lock className="h-3 w-3" />
                        ) : (
                          <Plus className="h-3.5 w-3.5" strokeWidth={3} />
                        )}
                        Add
                      </button>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </Drawer>

    <Modal
      open={zoomedDish !== null}
      onClose={() => setZoomedDish(null)}
      labelledBy="dish-photo-preview-title"
      className="sm:max-w-md overflow-hidden p-0"
    >
      {zoomedDish && (
        <div>
          <div className="relative aspect-[4/3] w-full bg-stone-900">
            <DishImage
              src={zoomedDish.image_url}
              alt={zoomedDish.name}
              cuisine={r?.cuisine}
              priority
              className="h-full w-full"
              emojiClassName="text-6xl"
            />
            <CloseButton
              onClick={() => setZoomedDish(null)}
              className="absolute right-3 top-3 bg-black/45 text-white backdrop-blur hover:bg-black/65 hover:text-white"
              label="Close dish photo"
            />
          </div>
          <div className="space-y-2 p-5">
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-2">
                <VegMark type={zoomedDish.veg_type} />
                <h3 id="dish-photo-preview-title" className="text-base font-extrabold text-stone-900 dark:text-white">
                  {zoomedDish.name}
                </h3>
              </div>
              <span className="text-base font-extrabold tabular-nums text-stone-900 dark:text-white">
                {formatINR(zoomedDish.price)}
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-3 text-xs text-stone-500 dark:text-stone-400">
              <Rating value={zoomedDish.rating} />
              <SpiceMeter level={zoomedDish.spice_level} />
              <span className="inline-flex items-center gap-1">
                <Clock className="h-3 w-3" /> ~{zoomedDish.eta_minutes} min
              </span>
              {zoomedDish.jain_friendly && (
                <span className="font-semibold text-teal-600 dark:text-teal-400">Jain ✓</span>
              )}
            </div>
            {r && (
              <p className="text-xs text-stone-500 dark:text-stone-400">
                From <strong className="text-stone-800 dark:text-stone-200">{r.name}</strong> · {r.cuisine}
              </p>
            )}
          </div>
        </div>
      )}
    </Modal>
    </>
  );
}
