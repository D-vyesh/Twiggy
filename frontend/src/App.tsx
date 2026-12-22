import { useEffect, useState } from "react";
import {
  Bot,
  CheckCircle2,
  MapPin,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  UtensilsCrossed,
  WifiOff,
} from "lucide-react";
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
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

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
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6">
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
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-800">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Backend Connected · {health.restaurants_count} restaurants ·{" "}
                {health.dishes_count} dishes
              </span>
            ) : (
              <span
                className="inline-flex items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-3 py-1 text-xs font-medium text-amber-800"
                title={healthError ?? "Connecting to FastAPI backend"}
              >
                <WifiOff className="h-3.5 w-3.5" />
                {healthError ? "Backend Offline (start FastAPI on :8000)" : "Checking backend..."}
              </span>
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
                    Monorepo Kickstart Ready!
                  </p>
                  <p className="mt-1 text-stone-600">
                    Try asking once Phase 2–4 are wired:{" "}
                    <span className="italic text-stone-800">
                      &ldquo;Order something spicy under ₹300 that arrives in 30
                      minutes, no peanuts, I&apos;m vegetarian.&rdquo;
                    </span>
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

        {/* Right: Live Cart & Profile Summary Panel */}
        <aside className="flex flex-col gap-5 lg:col-span-4">
          <div className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <ShoppingBag className="h-4 w-4 text-orange-600" />
                <h2 className="text-sm font-semibold text-stone-900">
                  Live Cart
                </h2>
              </div>
              <span className="text-xs text-stone-500">0 items</span>
            </div>
            <p className="mt-3 text-sm text-stone-500">
              Items added by Genie or external MCP clients (Claude Desktop,
              Cursor, MCP Inspector) will appear here live with server-validated
              diet &amp; allergen checks.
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
    </div>
  );
}
