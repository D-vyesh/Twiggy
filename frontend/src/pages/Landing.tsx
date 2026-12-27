import { useState } from "react";
import {
  ArrowRight,
  Ban,
  BadgeCheck,
  Bot,
  Check,
  CheckCircle2,
  Clock,
  Copy,
  Fingerprint,
  Flame,
  IndianRupee,
  KeyRound,
  Leaf,
  MessageSquareText,
  ShieldCheck,
  ShieldOff,
  Sparkles,
  Store,
  Wrench,
} from "lucide-react";
import type { AuthMode } from "../components/AuthModal";
import { Button } from "../components/ui/Button";
import { DishImage, Logo, Rating, SpiceMeter, VegMark } from "../components/ui/Food";
import { ThemeToggle } from "../components/ui/ThemeToggle";
import { cn } from "../lib/cn";
import { CITIES, type HealthStatus } from "../lib/types";

const MCP_TOOLS = [
  { name: "search_restaurants", desc: "Filter by cuisine, veg, price, rating, ETA" },
  { name: "get_menu", desc: "Full menu with safety flags" },
  { name: "add_to_cart", desc: "Guardrail-checked add" },
  { name: "view_cart", desc: "Live cart & budget" },
  { name: "preview_order", desc: "Issues a confirmation id" },
  { name: "place_order", desc: "Needs a valid confirmation id" },
  { name: "track_order", desc: "Live lifecycle status" },
  { name: "cancel_order", desc: "Cancel before dispatch" },
];

const GUARDRAILS = [
  { icon: Ban, title: "Allergen block", desc: "Dishes with your allergens are rejected at add_to_cart, in code, every time.", tint: "from-red-500 to-rose-500" },
  { icon: Leaf, title: "Diet lock", desc: "Veg, Jain, eggetarian and non-veg rules can't be talked around by any prompt.", tint: "from-emerald-500 to-teal-500" },
  { icon: IndianRupee, title: "₹2,000 re-confirm", desc: "High-value orders need an explicit second confirmation before placement.", tint: "from-amber-500 to-orange-500" },
  { icon: KeyRound, title: "Confirmation-ID gate", desc: "place_order only works with a fresh, unexpired id from preview_order.", tint: "from-brand-500 to-chili-500" },
  { icon: ShieldOff, title: "Injection-proof", desc: "Instructions hidden in restaurant data are treated as untrusted text.", tint: "from-violet-500 to-fuchsia-500" },
  { icon: Fingerprint, title: "Per-user isolation", desc: "Every cart and order belongs to exactly one user. No cross-account access.", tint: "from-sky-500 to-indigo-500" },
];

const STEPS = [
  { icon: MessageSquareText, title: "Say it like a human", desc: "“Something spicy under ₹300 in 30 minutes, no peanuts, I'm veg.”" },
  { icon: Wrench, title: "Genie calls MCP tools", desc: "Searches, reads menus and builds your cart. Every step is visible." },
  { icon: BadgeCheck, title: "Preview, then confirm", desc: "Nothing is ordered until you see the cart and say “yes”." },
];

interface LandingProps {
  health: HealthStatus | null;
  onAuth: (mode: AuthMode) => void;
}

export function Landing({ health, onAuth }: LandingProps) {
  const [copied, setCopied] = useState(false);
  const mcpUrl = `${window.location.origin}/mcp`;

  const copyMcp = async () => {
    try {
      await navigator.clipboard.writeText(mcpUrl);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      /* ignore */
    }
  };

  return (
    <div className="relative min-h-screen overflow-x-hidden">
      {/* Ambient background */}
      <div className="pointer-events-none absolute inset-x-0 top-0 -z-10 h-[900px] overflow-hidden">
        <div className="absolute -left-32 -top-40 h-[520px] w-[520px] animate-blob rounded-full bg-brand-300/40 blur-[110px] dark:bg-brand-600/20" />
        <div className="absolute -right-24 top-20 h-[460px] w-[460px] animate-blob rounded-full bg-rose-300/35 blur-[110px] [animation-delay:-5s] dark:bg-chili-600/15" />
        <div className="absolute left-1/3 top-[420px] h-[380px] w-[380px] animate-blob rounded-full bg-amber-200/40 blur-[100px] [animation-delay:-9s] dark:bg-amber-500/10" />
        <div className="bg-dots absolute inset-0 [mask-image:linear-gradient(to_bottom,black,transparent_85%)]" />
      </div>

      {/* Nav */}
      <header className="sticky top-0 z-40 px-3 pt-3">
        <div className="glass mx-auto flex max-w-6xl items-center justify-between rounded-2xl px-4 py-2.5 shadow-[0_8px_30px_-18px_rgba(28,25,23,0.35)] sm:px-5">
          <Logo />
          <nav className="hidden items-center gap-7 text-sm font-medium text-stone-600 md:flex dark:text-stone-300">
            <a href="#how" className="transition hover:text-brand-600">How it works</a>
            <a href="#guardrails" className="transition hover:text-brand-600">Guardrails</a>
            <a href="#mcp" className="transition hover:text-brand-600">MCP</a>
          </nav>
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <Button variant="ghost" size="sm" className="hidden sm:inline-flex" onClick={() => onAuth("login")}>
              Sign in
            </Button>
            <Button size="sm" onClick={() => onAuth("signup")}>
              Get started
            </Button>
          </div>
        </div>
      </header>

      {/* Hero */}
      <section className="mx-auto grid max-w-6xl items-center gap-14 px-5 pb-16 pt-14 sm:pt-20 lg:grid-cols-[1.05fr_0.95fr] lg:pb-24">
        <div className="animate-slide-up">
          <div className="inline-flex items-center gap-2 rounded-full border border-brand-200/80 bg-white/70 px-3 py-1.5 text-xs font-semibold text-brand-700 shadow-sm backdrop-blur dark:border-brand-500/25 dark:bg-white/[0.04] dark:text-brand-300">
            <span className="relative flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-brand-400 opacity-75" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-brand-500" />
            </span>
            Now live on remote MCP · Claude · Cursor · Gemini
          </div>
          <h1 className="mt-6 text-[2.75rem] font-extrabold leading-[1.04] text-stone-900 sm:text-6xl lg:text-[4.1rem] dark:text-white">
            Just say what <br className="hidden sm:block" />
            you're <span className="text-brand-gradient">craving.</span>
          </h1>
          <p className="mt-6 max-w-xl text-lg leading-relaxed text-stone-600 dark:text-stone-300">
            Twiggy Genie turns one sentence into the perfect order from{" "}
            <strong className="font-semibold text-stone-900 dark:text-white">
              {health ? health.restaurants_count : 120} restaurants
            </strong>{" "}
            across 6 cities, and checks your diet, allergens and budget <em className="not-italic font-semibold text-stone-900 dark:text-white">in code</em> before anything is placed.
          </p>
          <div className="mt-8 flex flex-col gap-3 sm:flex-row">
            <Button size="lg" onClick={() => onAuth("login")} rightIcon={<ArrowRight className="h-4 w-4" />}>
              Try a demo account
            </Button>
            <Button size="lg" variant="outline" onClick={() => onAuth("signup")}>
              Create your profile
            </Button>
          </div>
          <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-2 text-sm text-stone-500 dark:text-stone-400">
            {["No card needed", "Confirm before every order", "Works in any MCP client"].map((t) => (
              <span key={t} className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-emerald-500" /> {t}
              </span>
            ))}
          </div>
        </div>

        {/* Chat mockup */}
        <div className="relative mx-auto w-full max-w-md animate-slide-up [animation-delay:120ms] lg:max-w-none">
          <div className="absolute -inset-6 -z-10 rounded-[40px] bg-gradient-to-br from-brand-400/30 via-rose-400/20 to-amber-300/30 blur-2xl" />
          <div className="card overflow-hidden rounded-[28px]">
            <div className="flex items-center justify-between border-b border-stone-100 px-5 py-3.5 dark:border-white/[0.06]">
              <div className="flex items-center gap-2.5">
                <span className="flex h-8 w-8 items-center justify-center rounded-full bg-brand-gradient text-white">
                  <Sparkles className="h-4 w-4" />
                </span>
                <div>
                  <p className="text-sm font-bold text-stone-900 dark:text-white">Genie</p>
                  <p className="flex items-center gap-1 text-[11px] text-emerald-600">
                    <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" /> online
                  </p>
                </div>
              </div>
              <span className="rounded-full bg-stone-100 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider text-stone-500 dark:bg-white/[0.06] dark:text-stone-400">
                MCP
              </span>
            </div>
            <div className="space-y-3.5 bg-gradient-to-b from-cream/60 to-white p-5 dark:from-night-700/40 dark:to-night-800">
              <div className="ml-auto max-w-[85%] rounded-2xl rounded-br-md bg-brand-gradient px-4 py-2.5 text-sm text-white shadow-[0_8px_20px_-10px_rgba(234,88,12,0.7)]">
                Something spicy under ₹300 in 30 min. No peanuts, I'm veg 🌶️
              </div>
              <div className="flex flex-wrap gap-1.5">
                {[
                  { n: "search_restaurants", t: "142ms" },
                  { n: "get_menu", t: "38ms" },
                  { n: "add_to_cart", t: "51ms" },
                ].map((tool) => (
                  <span
                    key={tool.n}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-stone-200 bg-white px-2 py-1 font-mono text-[10.5px] text-stone-600 dark:border-white/10 dark:bg-white/[0.04] dark:text-stone-300"
                  >
                    <Check className="h-3 w-3 text-emerald-500" strokeWidth={3} />
                    {tool.n}
                    <span className="text-stone-400">{tool.t}</span>
                  </span>
                ))}
              </div>
              <div className="max-w-[90%] rounded-2xl rounded-bl-md border border-stone-200/70 bg-white px-4 py-3 text-sm text-stone-700 shadow-sm dark:border-white/[0.06] dark:bg-night-700 dark:text-stone-200">
                Found a match at <strong className="text-stone-900 dark:text-white">Spice Route Kitchen</strong>, 26 min away. Peanut-free and veg ✅
                <div className="mt-3 flex items-center gap-3 rounded-xl bg-stone-50 p-2.5 dark:bg-white/[0.04]">
                  <DishImage
                    src="/images/dishes/kadai-paneer.webp"
                    alt="Kadai Paneer"
                    cuisine="North Indian"
                    priority
                    className="h-12 w-14 shrink-0 rounded-lg ring-1 ring-black/5 dark:ring-white/10"
                    emojiClassName="text-xl"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      <VegMark type="veg" />
                      <p className="truncate text-[13px] font-semibold text-stone-900 dark:text-white">Kadai Paneer</p>
                    </div>
                    <div className="mt-1 flex items-center gap-2">
                      <SpiceMeter level={4} />
                      <Rating value={4.5} />
                    </div>
                  </div>
                  <span className="text-sm font-bold text-stone-900 dark:text-white">₹269</span>
                </div>
                <p className="mt-3 text-[13px]">Shall I place it? Reply <strong>“yes”</strong> to confirm.</p>
              </div>
            </div>
          </div>

          {/* Floating chips */}
          <div className="absolute -left-4 top-24 hidden animate-float rounded-2xl glass px-3 py-2 text-xs font-semibold text-stone-700 shadow-lg sm:flex sm:items-center sm:gap-2 dark:text-stone-200">
            <ShieldCheck className="h-4 w-4 text-emerald-500" /> Peanut blocked
          </div>
          <div className="absolute -right-3 bottom-16 hidden animate-float-slow rounded-2xl glass px-3 py-2 text-xs font-semibold text-stone-700 shadow-lg sm:flex sm:items-center sm:gap-2 dark:text-stone-200">
            <Clock className="h-4 w-4 text-brand-500" /> ETA 26 min
          </div>
        </div>
      </section>

      {/* Stats strip */}
      <section className="mx-auto max-w-6xl px-5">
        <div className="card grid grid-cols-2 divide-stone-100 overflow-hidden rounded-3xl sm:grid-cols-4 sm:divide-x dark:divide-white/[0.06]">
          {[
            { label: "Restaurants", value: health?.restaurants_count ?? "120", icon: Store },
            { label: "Dishes", value: health ? health.dishes_count.toLocaleString("en-IN") : "3,000", icon: Flame },
            { label: "Open right now", value: health?.open_restaurants_count ?? "—", icon: Clock },
            { label: "Cities", value: "6", icon: Sparkles },
          ].map((s) => (
            <div key={s.label} className="flex items-center gap-3 p-5 sm:p-6">
              <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-brand-50 text-brand-600 dark:bg-brand-500/10 dark:text-brand-300">
                <s.icon className="h-5 w-5" />
              </span>
              <div>
                <div className="font-display text-2xl font-extrabold tabular-nums text-stone-900 dark:text-white">{s.value}</div>
                <div className="text-xs font-medium text-stone-500 dark:text-stone-400">{s.label}</div>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* How it works */}
      <section id="how" className="mx-auto max-w-6xl scroll-mt-24 px-5 py-24">
        <SectionHeading eyebrow="How it works" title="From craving to doorstep in three steps" />
        <div className="mt-12 grid gap-5 md:grid-cols-3">
          {STEPS.map((step, i) => (
            <div key={step.title} className="card group relative overflow-hidden p-7 transition hover:-translate-y-1">
              <span className="absolute right-5 top-4 font-display text-6xl font-extrabold text-stone-100 transition group-hover:text-brand-100 dark:text-white/[0.04] dark:group-hover:text-brand-500/10">
                0{i + 1}
              </span>
              <span className="relative flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-gradient text-white shadow-[0_10px_24px_-10px_rgba(234,88,12,0.8)]">
                <step.icon className="h-5 w-5" />
              </span>
              <h3 className="relative mt-5 text-lg font-bold text-stone-900 dark:text-white">{step.title}</h3>
              <p className="relative mt-2 text-sm leading-relaxed text-stone-600 dark:text-stone-400">{step.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Guardrails */}
      <section id="guardrails" className="relative scroll-mt-24 py-24">
        <div className="absolute inset-0 -z-10 bg-gradient-to-b from-transparent via-brand-50/60 to-transparent dark:via-brand-500/[0.04]" />
        <div className="mx-auto max-w-6xl px-5">
          <SectionHeading
            eyebrow="Safety in code, not in prompts"
            title="Guardrails the AI can't talk its way around"
            subtitle="Every check runs in the backend, below the agent. Even a client connected straight to /mcp can't skip them."
          />
          <div className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {GUARDRAILS.map((g) => (
              <div key={g.title} className="card group p-6 transition hover:-translate-y-1">
                <span className={cn("flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br text-white shadow-md", g.tint)}>
                  <g.icon className="h-5 w-5" />
                </span>
                <h3 className="mt-4 font-bold text-stone-900 dark:text-white">{g.title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-stone-600 dark:text-stone-400">{g.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* MCP */}
      <section id="mcp" className="mx-auto max-w-6xl scroll-mt-24 px-5 py-24">
        <div className="relative overflow-hidden rounded-[32px] bg-stone-950 p-8 text-white sm:p-12 dark:ring-1 dark:ring-white/10">
          <div className="absolute -right-20 -top-24 h-80 w-80 rounded-full bg-brand-500/30 blur-[90px]" />
          <div className="absolute -bottom-24 left-10 h-72 w-72 rounded-full bg-chili-500/20 blur-[90px]" />
          <div className="relative grid gap-10 lg:grid-cols-[0.9fr_1.1fr] lg:items-center">
            <div>
              <span className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-xs font-semibold text-brand-200">
                <Bot className="h-3.5 w-3.5" /> Use it anywhere
              </span>
              <h2 className="mt-4 text-3xl font-extrabold leading-tight sm:text-4xl">
                One MCP server. <br />
                <span className="text-brand-gradient">Every AI assistant.</span>
              </h2>
              <p className="mt-4 text-stone-300">
                Connect Claude Desktop, Cursor or MCP Inspector over Streamable HTTP with your personal bearer token.
                Genie runs on the exact same 8 tools.
              </p>
              <button
                type="button"
                onClick={copyMcp}
                className="mt-6 flex w-full items-center gap-3 rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-left font-mono text-sm transition hover:border-brand-400/50 hover:bg-white/10 sm:w-auto"
              >
                <span className="rounded-md bg-emerald-500/20 px-1.5 py-0.5 text-[10px] font-bold text-emerald-300">POST</span>
                <span className="truncate text-stone-200">{mcpUrl}</span>
                {copied ? <Check className="h-4 w-4 shrink-0 text-emerald-400" /> : <Copy className="h-4 w-4 shrink-0 text-stone-400" />}
              </button>
            </div>
            <div className="grid gap-2.5 sm:grid-cols-2">
              {MCP_TOOLS.map((tool, i) => (
                <div
                  key={tool.name}
                  className="animate-slide-up rounded-2xl border border-white/10 bg-white/[0.04] p-3.5 transition hover:border-brand-400/40 hover:bg-white/[0.07]"
                  style={{ animationDelay: `${i * 50}ms` }}
                >
                  <code className="text-[13px] font-semibold text-brand-200">{tool.name}</code>
                  <p className="mt-1 text-xs text-stone-400">{tool.desc}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* Cities + CTA */}
      <section className="mx-auto max-w-6xl px-5 pb-24 text-center">
        <SectionHeading eyebrow="Delivering in" title="Six cities and counting" />
        <div className="mt-8 flex flex-wrap justify-center gap-2.5">
          {CITIES.map((c) => (
            <span key={c} className="card rounded-full px-5 py-2.5 text-sm font-semibold text-stone-700 dark:text-stone-200">
              📍 {c}
            </span>
          ))}
        </div>
        <div className="mt-16 flex flex-col items-center">
          <Button size="lg" onClick={() => onAuth("login")} rightIcon={<ArrowRight className="h-4 w-4" />}>
            Start ordering with Genie
          </Button>
        </div>
      </section>

      <footer className="border-t border-stone-200/70 dark:border-white/[0.06]">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 px-5 py-8 text-sm text-stone-500 sm:flex-row dark:text-stone-400">
          <Logo size="sm" />
          <p>Built for AccioJob AI Open 2026 · AI food ordering over remote MCP</p>
        </div>
      </footer>
    </div>
  );
}

function SectionHeading({ eyebrow, title, subtitle }: { eyebrow: string; title: string; subtitle?: string }) {
  return (
    <div className="mx-auto max-w-2xl text-center">
      <p className="text-xs font-bold uppercase tracking-[0.18em] text-brand-600 dark:text-brand-400">{eyebrow}</p>
      <h2 className="mt-3 text-3xl font-extrabold text-stone-900 sm:text-4xl dark:text-white">{title}</h2>
      {subtitle && <p className="mt-4 text-base leading-relaxed text-stone-600 dark:text-stone-400">{subtitle}</p>}
    </div>
  );
}
