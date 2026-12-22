import { useEffect, useState } from "react";
import {
  Bot,
  CheckCircle2,
  LogIn,
  MapPin,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  UserCircle2,
  UtensilsCrossed,
  WifiOff,
} from "lucide-react";
import { AuthModal } from "./components/AuthModal";
import { ProfileDrawer } from "./components/ProfileDrawer";
import { useAuth } from "./context/AuthContext";
import { fetchHealth } from "./lib/api";
import type { HealthStatus } from "./lib/types";

const MCP_TOOLS = [
  "search_restaurants",
  "get_menu",
  "add_to_cart",
  "view_cart",
  "preview_order",
  "place_order",
  "track_order",
  "cancel_order",
];

export default function App() {
  const { user, loading: authLoading } = useAuth();
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);

  useEffect(() => {
    let active = true;
    fetchHealth()
      .then((data) => {
        if (active) {
          setHealth(data);
          setHealthError(null);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setHealthError(err instanceof Error ? err.message : "Backend offline");
        }
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="min-h-screen flex flex-col bg-stone-50 text-stone-900">
      <header className="sticky top-0 z-10 border-b border-stone-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-orange-600 text-white shadow-sm">
              <UtensilsCrossed className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight text-stone-900">
                Twiggy Genie
              </h1>
              <p className="text-xs text-stone-500">
                AI Food Ordering over Remote MCP
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {health ? (
              <span className="hidden items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-800 sm:inline-flex">
                <CheckCircle2 className="h-3.5 w-3.5" />
                {health.restaurants_count} restaurants · {health.dishes_count} dishes
              </span>
            ) : (
              <span
                className="hidden items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-3 py-1 text-xs font-medium text-amber-800 sm:inline-flex"
                title={healthError ?? "Connecting to FastAPI backend"}
              >
                <WifiOff className="h-3.5 w-3.5" />
                {healthError ? "Backend Offline (:8000)" : "Checking backend..."}
              </span>
            )}

            {authLoading ? (
              <span className="rounded-xl bg-stone-100 px-3 py-1.5 text-xs text-stone-500">
                Loading...
              </span>
            ) : user ? (
              <button
                type="button"
                onClick={() => setProfileOpen(true)}
                className="inline-flex items-center gap-2 rounded-xl border border-stone-200 bg-white px-3 py-1.5 text-xs font-medium text-stone-800 shadow-2xs transition hover:border-orange-300 hover:bg-orange-50/40"
              >
                <UserCircle2 className="h-4 w-4 text-orange-600" />
                <span className="font-semibold">{user.name}</span>
                <span className="rounded-md bg-stone-100 px-1.5 py-0.5 uppercase text-[10px] font-semibold text-stone-700">
                  {user.diet}
                </span>
                <span className="hidden text-stone-500 md:inline">· {user.city}</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={() => setAuthModalOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-orange-600 px-3.5 py-1.5 text-xs font-semibold text-white shadow-xs transition hover:bg-orange-700"
              >
                <LogIn className="h-3.5 w-3.5" />
                Sign In / Sign Up
              </button>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto grid w-full max-w-7xl flex-1 grid-cols-1 gap-6 px-4 py-6 sm:px-6 lg:grid-cols-12">
        {/* Left: Genie Conversational Workspace */}
        <section className="flex flex-col rounded-2xl border border-stone-200 bg-white shadow-sm lg:col-span-8">
          <div className="flex items-center justify-between border-b border-stone-100 px-5 py-4">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-orange-600" />
              <h2 className="text-sm font-semibold text-stone-900">
                Genie Chat Workspace
              </h2>
            </div>
            <span className="rounded-md bg-stone-100 px-2 py-0.5 text-xs font-medium text-stone-600">
              MCP-Powered Agent
            </span>
          </div>

          <div className="flex flex-1 flex-col justify-between p-5">
            <div className="space-y-4">
              <div className="flex items-start gap-3">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-orange-100 text-orange-700">
                  <Bot className="h-4 w-4" />
                </div>
                <div className="rounded-2xl rounded-tl-sm bg-stone-100 px-4 py-3 text-sm text-stone-800">
                  <p className="font-medium text-stone-900">
                    {user
                      ? `Welcome back, ${user.name}!`
                      : "Sign in to activate your personalized diet & allergen guardrails."}
                  </p>
                  <p className="mt-1 text-stone-600">
                    Phase 2 Auth, Commerce API, ETA engine, and code-level guardrails
                    are now live. Genie streaming chat connects over{" "}
                    <code className="rounded bg-white px-1 py-0.5 text-xs">/mcp</code> in
                    Phase 3–4.
                  </p>
                </div>
              </div>

              <div className="rounded-xl border border-stone-200 bg-stone-50 p-4">
                <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-stone-500">
                  <ShieldCheck className="h-4 w-4 text-emerald-600" />
                  Contract Tools &amp; Code-Level Guardrails
                </div>
                <div className="mt-3 flex flex-wrap gap-2">
                  {MCP_TOOLS.map((tool) => (
                    <code
                      key={tool}
                      className="rounded-md border border-stone-200 bg-white px-2.5 py-1 text-xs font-medium text-stone-700"
                    >
                      {tool}
                    </code>
                  ))}
                </div>
              </div>
            </div>

            <div className="mt-6 flex items-center gap-2 rounded-xl border border-stone-200 bg-stone-50 px-3 py-2 text-sm text-stone-400">
              <input
                type="text"
                disabled
                placeholder="Streaming Genie chat + tool-call trace connects in Phase 4..."
                className="w-full bg-transparent text-stone-600 placeholder:text-stone-400 focus:outline-none"
              />
            </div>
          </div>
        </section>

        {/* Right: Active Guardrail Profile & Live Cart Panel */}
        <aside className="flex flex-col gap-5 lg:col-span-4">
          <div className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-emerald-600" />
                <h2 className="text-sm font-semibold text-stone-900">
                  Active Safety Profile
                </h2>
              </div>
              {user && (
                <button
                  type="button"
                  onClick={() => setProfileOpen(true)}
                  className="text-xs font-semibold text-orange-600 hover:underline"
                >
                  Edit
                </button>
              )}
            </div>

            {user ? (
              <div className="mt-3 space-y-2 text-xs text-stone-600">
                <div className="flex justify-between">
                  <span className="text-stone-500">Diet</span>
                  <span className="font-semibold uppercase text-stone-900">{user.diet}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-stone-500">Default Budget</span>
                  <span className="font-semibold text-stone-900">₹{user.default_budget}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-stone-500">City</span>
                  <span className="font-semibold text-stone-900">{user.city}</span>
                </div>
                <div>
                  <span className="text-stone-500">Address:</span>{" "}
                  <span className="text-stone-800">{user.address}</span>
                </div>
                <div>
                  <span className="text-stone-500">Blocked Allergens:</span>
                  <div className="mt-1 flex flex-wrap gap-1">
                    {user.allergens.length > 0 ? (
                      user.allergens.map((a) => (
                        <span
                          key={a}
                          className="rounded-full bg-red-50 px-2 py-0.5 text-[11px] font-medium text-red-700"
                        >
                          {a}
                        </span>
                      ))
                    ) : (
                      <span className="text-stone-400">None</span>
                    )}
                  </div>
                </div>
              </div>
            ) : (
              <div className="mt-3">
                <p className="text-xs text-stone-500">
                  Sign in or use a demo account to configure diet, allergens, address,
                  and budget guardrails.
                </p>
                <button
                  type="button"
                  onClick={() => setAuthModalOpen(true)}
                  className="mt-3 w-full rounded-xl border border-orange-300 bg-orange-50 py-2 text-xs font-semibold text-orange-900 hover:bg-orange-100"
                >
                  Open Sign In / Demo Accounts
                </button>
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <ShoppingBag className="h-4 w-4 text-orange-600" />
                <h2 className="text-sm font-semibold text-stone-900">Live Cart</h2>
              </div>
              <span className="text-xs text-stone-500">0 items</span>
            </div>
            <p className="mt-3 text-sm text-stone-500">
              Cart API is live at{" "}
              <code className="rounded bg-stone-100 px-1 py-0.5 text-xs">/api/cart</code>;
              live reactive cart UI connects alongside Genie in Phase 4.
            </p>
          </div>

          <div className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
            <div className="flex items-center gap-2">
              <MapPin className="h-4 w-4 text-orange-600" />
              <h2 className="text-sm font-semibold text-stone-900">
                Dataset Coverage (6 Cities)
              </h2>
            </div>
            <p className="mt-2 text-xs text-stone-600">
              Bengaluru · Mumbai · Delhi · Hyderabad · Pune · Chennai
            </p>
            <div className="mt-3 grid grid-cols-2 gap-2 text-xs">
              <div className="rounded-lg bg-stone-50 p-2.5">
                <div className="text-stone-500">Open Restaurants</div>
                <div className="mt-0.5 text-base font-semibold text-stone-900">
                  {health ? health.open_restaurants_count : "—"}
                </div>
              </div>
              <div className="rounded-lg bg-stone-50 p-2.5">
                <div className="text-stone-500">Closed (Blocked)</div>
                <div className="mt-0.5 text-base font-semibold text-stone-900">
                  {health ? health.closed_restaurants_count : "—"}
                </div>
              </div>
            </div>
          </div>
        </aside>
      </main>

      <AuthModal isOpen={authModalOpen} onClose={() => setAuthModalOpen(false)} />
      <ProfileDrawer isOpen={profileOpen} onClose={() => setProfileOpen(false)} />
    </div>
  );
}
