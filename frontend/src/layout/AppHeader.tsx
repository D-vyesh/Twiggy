import { Compass, Receipt, Users, WifiOff } from "lucide-react";
import type { ReactNode } from "react";
import { useAuth } from "../context/AuthContext";
import { cn } from "../lib/cn";
import { firstName } from "../lib/format";
import { DIET_LABELS, type HealthStatus } from "../lib/types";
import { Avatar, Logo } from "../components/ui/Food";
import { GenieIcon } from "../components/ui/GenieLogo";
import { ThemeToggle } from "../components/ui/ThemeToggle";

export type WorkspaceTab = "genie" | "explore" | "group" | "orders";

export const TAB_META: Record<WorkspaceTab, { label: string; icon: ReactNode }> = {
  genie: { label: "Genie", icon: <GenieIcon className="h-4 w-4" /> },
  explore: { label: "Explore", icon: <Compass className="h-4 w-4" /> },
  group: { label: "Group", icon: <Users className="h-4 w-4" /> },
  orders: { label: "Orders", icon: <Receipt className="h-4 w-4" /> },
};

export const TAB_ORDER: WorkspaceTab[] = ["genie", "explore", "group", "orders"];

interface AppHeaderProps {
  tab: WorkspaceTab;
  onTab: (tab: WorkspaceTab) => void;
  health: HealthStatus | null;
  healthError: string | null;
  hasActiveOrder: boolean;
  onOpenProfile: () => void;
}

export function AppHeader({ tab, onTab, health, healthError, hasActiveOrder, onOpenProfile }: AppHeaderProps) {
  const { user } = useAuth();

  return (
    <header className="sticky top-0 z-40 border-b border-stone-200/60 bg-cream/80 backdrop-blur-xl dark:border-white/[0.06] dark:bg-night/80">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6">
        <Logo />

        {/* Desktop tabs */}
        <nav className="relative hidden items-center gap-1 rounded-2xl bg-stone-900/[0.04] p-1 md:flex dark:bg-white/[0.05]" aria-label="Workspace">
          {TAB_ORDER.map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => onTab(t)}
              aria-current={tab === t ? "page" : undefined}
              className={cn(
                "relative flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition-all",
                tab === t
                  ? "bg-white text-stone-900 shadow-[0_2px_8px_-2px_rgba(28,25,23,0.15)] dark:bg-white/10 dark:text-white"
                  : "text-stone-500 hover:text-stone-900 dark:text-stone-400 dark:hover:text-white"
              )}
            >
              <span className={cn(tab === t && "text-brand-600 dark:text-brand-400")}>{TAB_META[t].icon}</span>
              {TAB_META[t].label}
              {t === "orders" && hasActiveOrder && (
                <span className="absolute right-2 top-1.5 flex h-2 w-2">
                  <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
                  <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-500" />
                </span>
              )}
            </button>
          ))}
        </nav>

        <div className="flex items-center gap-2">
          {health ? (
            <span className="hidden items-center gap-2 rounded-full border border-emerald-200/80 bg-emerald-50/80 px-3 py-1.5 text-xs font-semibold text-emerald-700 lg:inline-flex dark:border-emerald-500/20 dark:bg-emerald-500/10 dark:text-emerald-300">
              <span className="relative flex h-2 w-2">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-500" />
              </span>
              {health.open_restaurants_count} open now
            </span>
          ) : (
            <span
              title={healthError ?? "Connecting to backend"}
              className="hidden items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-800 lg:inline-flex dark:border-amber-500/20 dark:bg-amber-500/10 dark:text-amber-300"
            >
              <WifiOff className="h-3.5 w-3.5" />
              {healthError ? "Backend offline" : "Connecting…"}
            </span>
          )}
          <ThemeToggle />
          {user && (
            <button
              type="button"
              onClick={onOpenProfile}
              className="flex items-center gap-2 rounded-2xl border border-stone-200/80 bg-white/80 py-1 pl-1 pr-1 transition hover:border-brand-300 hover:shadow-sm sm:pr-3 dark:border-white/10 dark:bg-white/[0.04] dark:hover:border-brand-500/40"
              aria-label="Open profile and guardrails"
            >
              <Avatar name={user.name} src={user.avatar_url} size="sm" />
              <span className="hidden text-left leading-tight sm:block">
                <span className="block text-[13px] font-bold text-stone-900 dark:text-white">{firstName(user.name)}</span>
                <span className="block text-[10px] font-semibold uppercase tracking-wide text-stone-500 dark:text-stone-400">
                  {DIET_LABELS[user.diet]} · {user.city}
                </span>
              </span>
            </button>
          )}
        </div>
      </div>
    </header>
  );
}

export function MobileTabBar({ tab, onTab, hasActiveOrder }: { tab: WorkspaceTab; onTab: (t: WorkspaceTab) => void; hasActiveOrder: boolean }) {
  return (
    <nav
      aria-label="Workspace"
      className="fixed inset-x-0 bottom-0 z-40 border-t border-stone-200/70 bg-white/90 pb-[env(safe-area-inset-bottom)] backdrop-blur-xl md:hidden dark:border-white/[0.06] dark:bg-night-800/90"
    >
      <div className="grid grid-cols-4">
        {TAB_ORDER.map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => onTab(t)}
            aria-current={tab === t ? "page" : undefined}
            className={cn(
              "relative flex flex-col items-center gap-1 py-2.5 text-[11px] font-semibold transition",
              tab === t ? "text-brand-600 dark:text-brand-400" : "text-stone-500 dark:text-stone-400"
            )}
          >
            {tab === t && <span className="absolute inset-x-8 top-0 h-0.5 rounded-full bg-brand-gradient" />}
            <span className="relative">
              {TAB_META[t].icon}
              {t === "orders" && hasActiveOrder && (
                <span className="absolute -right-1 -top-1 h-2 w-2 rounded-full bg-emerald-500 ring-2 ring-white dark:ring-night-800" />
              )}
            </span>
            {TAB_META[t].label}
          </button>
        ))}
      </div>
    </nav>
  );
}
