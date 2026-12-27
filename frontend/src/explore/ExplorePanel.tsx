import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, RefreshCw, SearchX } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { fetchContextSuggestions, searchRestaurants } from "../lib/api";
import { useDebounced } from "../lib/hooks";
import type { ContextualSuggestions, Restaurant, RestaurantFilters } from "../lib/types";
import { Button } from "../components/ui/Button";
import { EmptyState, Skeleton } from "../components/ui/Feedback";
import { ContextBanner } from "./ContextBanner";
import { FilterBar, type ExploreFilterState } from "./FilterBar";
import { MenuDrawer } from "./MenuDrawer";
import { RestaurantCard } from "./RestaurantCard";

interface ExplorePanelProps {
  onAskGenie?: (prompt: string) => void;
}

export function ExplorePanel({ onAskGenie }: ExplorePanelProps) {
  const { token, user } = useAuth();
  const [filters, setFilters] = useState<ExploreFilterState>(() => ({
    query: "",
    city: user?.city ?? "Bengaluru",
    cuisine: null,
    vegOnly: false,
    jainOnly: false,
    spicyOnly: false,
    topRated: false,
    fast: false,
    budget: false,
    showClosed: false,
    safeOnly: true,
  }));
  const [results, setResults] = useState<Restaurant[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [openId, setOpenId] = useState<string | null>(null);
  const [contextSuggestions, setContextSuggestions] = useState<ContextualSuggestions | null>(null);

  // Follow profile city changes
  useEffect(() => {
    if (user?.city) {
      setFilters((f) => (f.city === user.city ? f : { ...f, city: user.city }));
    }
  }, [user?.city]);

  // Load B4 time-of-day & live city weather recommendations for the selected Explore city
  useEffect(() => {
    if (!token) return;
    let active = true;
    fetchContextSuggestions(token, filters.city)
      .then((data) => {
        if (active) setContextSuggestions(data);
      })
      .catch(() => {
        if (active) setContextSuggestions(null);
      });
    return () => {
      active = false;
    };
  }, [token, filters.city, user?.diet, user?.allergens]);

  const debouncedQuery = useDebounced(filters.query, 320);

  const apiFilters = useMemo<RestaurantFilters>(
    () => ({
      city: filters.city,
      query: debouncedQuery.trim() || undefined,
      cuisine: filters.cuisine ?? undefined,
      veg_only: filters.vegOnly || undefined,
      jain_only: filters.jainOnly || undefined,
      min_spice_level: filters.spicyOnly ? 3 : undefined,
      min_rating: filters.topRated ? 4 : undefined,
      max_eta_minutes: filters.fast ? 30 : undefined,
      max_price: filters.budget ? 300 : undefined,
      include_closed: filters.showClosed,
      safe_only: filters.safeOnly,
      limit: 60,
    }),
    [filters.city, debouncedQuery, filters.cuisine, filters.vegOnly, filters.jainOnly, filters.spicyOnly, filters.topRated, filters.fast, filters.budget, filters.showClosed, filters.safeOnly]
  );

  useEffect(() => {
    if (!token) return;
    let active = true;
    setLoading(true);
    setError(null);
    searchRestaurants(token, apiFilters)
      .then((data) => {
        if (!active) return;
        const sorted = [...data].sort((a, b) => Number(b.is_open) - Number(a.is_open));
        setResults(sorted);
      })
      .catch((err: unknown) => active && setError(err instanceof Error ? err.message : "Could not load restaurants"))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [token, apiFilters, reloadKey]);

  const openCount = results.filter((r) => r.is_open).length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold text-stone-900 sm:text-3xl dark:text-white">
            Explore <span className="text-brand-gradient">{filters.city}</span>
          </h1>
          <p className="mt-1 text-sm text-stone-500 dark:text-stone-400">
            {filters.safeOnly
              ? "Only showing dishes that pass your diet and allergen guardrails."
              : "Showing everything. Unsafe dishes are still blocked at checkout."}
          </p>
        </div>
        {!loading && !error && (
          <p className="text-sm font-medium text-stone-500 dark:text-stone-400">
            <span className="font-bold text-stone-900 dark:text-white">{results.length}</span> restaurants ·{" "}
            <span className="text-emerald-600 dark:text-emerald-400">{openCount} open</span>
          </p>
        )}
      </div>

      <ContextBanner
        suggestions={contextSuggestions}
        activeCuisine={filters.cuisine}
        onSelectCuisine={(cuisine) =>
          setFilters((f) => ({ ...f, cuisine: f.cuisine === cuisine ? null : cuisine }))
        }
        onAskGenie={(prompt) => onAskGenie?.(prompt)}
      />

      <FilterBar value={filters} onChange={setFilters} />

      {error ? (
        <div className="card">
          <EmptyState
            icon={<AlertTriangle className="h-7 w-7" />}
            title="Couldn't load restaurants"
            description={error}
            action={
              <Button variant="outline" size="sm" leftIcon={<RefreshCw className="h-4 w-4" />} onClick={() => setReloadKey((k) => k + 1)}>
                Try again
              </Button>
            }
          />
        </div>
      ) : loading ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="card overflow-hidden">
              <Skeleton className="h-32 rounded-none" />
              <div className="space-y-2.5 p-4">
                <Skeleton className="h-4 w-2/3" />
                <Skeleton className="h-3 w-1/2" />
                <Skeleton className="h-3 w-full" />
              </div>
            </div>
          ))}
        </div>
      ) : results.length === 0 ? (
        <div className="card">
          <EmptyState
            icon={<SearchX className="h-7 w-7" />}
            title="Nothing matches yet"
            description="Try removing a filter, searching for something else, or switching city."
            action={
              <Button
                variant="subtle"
                size="sm"
                onClick={() =>
                  setFilters((f) => ({
                    ...f,
                    query: "",
                    cuisine: null,
                    vegOnly: false,
                    jainOnly: false,
                    spicyOnly: false,
                    topRated: false,
                    fast: false,
                    budget: false,
                  }))
                }
              >
                Reset filters
              </Button>
            }
          />
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {results.map((r, i) => (
            <RestaurantCard key={r.id} restaurant={r} index={i} onOpen={() => setOpenId(r.id)} />
          ))}
        </div>
      )}

      <MenuDrawer restaurantId={openId} onClose={() => setOpenId(null)} />
    </div>
  );
}
