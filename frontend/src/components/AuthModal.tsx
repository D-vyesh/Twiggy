import { useEffect, useState, type FormEvent } from "react";
import {
  ArrowRight,
  Ban,
  Eye,
  EyeOff,
  IndianRupee,
  Lock,
  Mail,
  MapPin,
  ShieldCheck,
  Sparkles,
  User,
  Utensils,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { cn } from "../lib/cn";
import { firstName } from "../lib/format";
import { CITIES, type DietType } from "../lib/types";
import { AllergenPicker, DietPicker } from "../profile/Pickers";
import { Button } from "./ui/Button";
import { FormSection, Input, Label, Select } from "./ui/Field";
import { Logo } from "./ui/Food";
import { CloseButton, Modal } from "./ui/Modal";

export type AuthMode = "login" | "signup";

interface AuthModalProps {
  isOpen: boolean;
  onClose: () => void;
  initialMode?: AuthMode;
}

const DEMO_PASSWORD = "TwiggyDemo123!";

const DEMO_ACCOUNTS = [
  {
    email: "veg.demo@twiggy.app",
    name: "Aarav",
    emoji: "🥗",
    diet: "Vegetarian",
    city: "Bengaluru",
    note: "Peanut allergy",
  },
  {
    email: "nonveg.demo@twiggy.app",
    name: "Meera",
    emoji: "🍗",
    diet: "Non-veg",
    city: "Mumbai",
    note: "No restrictions",
  },
];

export function AuthModal({ isOpen, onClose, initialMode = "login" }: AuthModalProps) {
  const { login, signup } = useAuth();
  const toast = useToast();
  const [mode, setMode] = useState<AuthMode>(initialMode);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [name, setName] = useState("");
  const [city, setCity] = useState<string>("Bengaluru");
  const [address, setAddress] = useState("100 Feet Road, Indiranagar");
  const [diet, setDiet] = useState<DietType>("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [defaultBudget, setDefaultBudget] = useState<number>(500);

  const [submitting, setSubmitting] = useState(false);
  const [demoLoading, setDemoLoading] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen) {
      setMode(initialMode);
      setError(null);
    }
  }, [isOpen, initialMode]);

  const switchMode = (next: AuthMode) => {
    setMode(next);
    setError(null);
  };

  const demoLogin = async (demoEmail: string) => {
    setError(null);
    setDemoLoading(demoEmail);
    try {
      await login({ email: demoEmail, password: DEMO_PASSWORD });
      const account = DEMO_ACCOUNTS.find((d) => d.email === demoEmail);
      toast.success(`Welcome, ${account?.name ?? "friend"}!`, { description: "Your guardrails are active." });
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Demo login failed");
    } finally {
      setDemoLoading(null);
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "login") {
        await login({ email, password });
        toast.success("Welcome back!", { description: "Signed in successfully." });
      } else {
        const finalName = name.trim() || "Twiggy User";
        await signup({
          email,
          password,
          name: finalName,
          city,
          address: address.trim() || `Central ${city}`,
          diet,
          allergens,
          default_budget: Number(defaultBudget) || 500,
        });
        toast.success(`Welcome, ${firstName(finalName)}!`, { description: "Your profile and guardrails are set." });
      }
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal open={isOpen} onClose={onClose} labelledBy="auth-title" className="sm:max-w-4xl">
      <div className="grid md:grid-cols-[0.9fr_1.1fr]">
        {/* Brand panel */}
        <aside className="relative hidden overflow-hidden bg-brand-gradient p-8 text-white md:flex md:flex-col md:justify-between">
          <div className="absolute -right-16 -top-16 h-56 w-56 rounded-full bg-white/15 blur-2xl" />
          <div className="absolute -bottom-20 -left-10 h-64 w-64 rounded-full bg-rose-900/25 blur-3xl" />
          <div className="relative">
            <div className="inline-flex items-center gap-2 rounded-full bg-white/15 px-3 py-1 text-xs font-semibold backdrop-blur">
              <Sparkles className="h-3.5 w-3.5" /> AI ordering, safely
            </div>
            <h2 className="mt-5 text-3xl font-extrabold leading-tight">
              Your cravings.
              <br />
              Your rules.
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-white/85">
              Tell Genie what you feel like eating. Your diet, allergens and budget are checked in code
              on every single order.
            </p>
          </div>
          <ul className="relative mt-8 space-y-3 text-sm">
            {[
              { icon: <Ban className="h-4 w-4" />, text: "Allergens blocked before they reach your cart" },
              { icon: <Utensils className="h-4 w-4" />, text: "Diet rules that the AI can't override" },
              { icon: <ShieldCheck className="h-4 w-4" />, text: "Nothing is ordered until you say yes" },
            ].map((item) => (
              <li key={item.text} className="flex items-start gap-3">
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-white/20 backdrop-blur">
                  {item.icon}
                </span>
                <span className="pt-1 text-white/90">{item.text}</span>
              </li>
            ))}
          </ul>
          <div className="pointer-events-none absolute bottom-6 right-6 animate-float text-5xl opacity-90">🍛</div>
          <div className="pointer-events-none absolute right-24 top-1/2 animate-float-slow text-3xl opacity-80">🌶️</div>
        </aside>

        {/* Form panel */}
        <div className="relative p-6 sm:p-8">
          <CloseButton onClick={onClose} className="absolute right-4 top-4" label="Close sign in" />
          <Logo size="sm" className="md:hidden" />
          <h2 id="auth-title" className="mt-4 text-2xl font-extrabold text-stone-900 md:mt-0 dark:text-white">
            {mode === "login" ? "Welcome back" : "Create your profile"}
          </h2>
          <p className="mt-1 text-sm text-stone-500 dark:text-stone-400">
            {mode === "login"
              ? "Sign in to keep ordering with your guardrails on."
              : "Takes 30 seconds. You can change it any time."}
          </p>

          {/* Segmented control */}
          <div className="relative mt-5 grid grid-cols-2 rounded-2xl bg-stone-100 p-1 text-sm font-semibold dark:bg-white/[0.05]">
            <span
              className={cn(
                "absolute inset-y-1 left-1 w-[calc(50%-4px)] rounded-xl bg-white shadow-sm transition-transform duration-300 dark:bg-white/10",
                mode === "signup" && "translate-x-full"
              )}
            />
            {(["login", "signup"] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => switchMode(m)}
                className={cn(
                  "relative z-10 rounded-xl py-2 transition-colors",
                  mode === m ? "text-stone-900 dark:text-white" : "text-stone-500 hover:text-stone-800 dark:text-stone-400"
                )}
              >
                {m === "login" ? "Sign in" : "Create account"}
              </button>
            ))}
          </div>

          {mode === "login" && (
            <div className="mt-5">
              <p className="mb-2 text-[11px] font-bold uppercase tracking-[0.12em] text-stone-400">
                One-click demo accounts
              </p>
              <div className="grid gap-2 sm:grid-cols-2">
                {DEMO_ACCOUNTS.map((acc) => (
                  <button
                    key={acc.email}
                    type="button"
                    disabled={demoLoading !== null}
                    onClick={() => demoLogin(acc.email)}
                    className="group flex items-center gap-3 rounded-2xl border border-stone-200 bg-gradient-to-br from-white to-brand-50/40 p-3 text-left transition-all hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-[0_10px_24px_-14px_rgba(234,88,12,0.6)] disabled:opacity-60 dark:border-white/10 dark:from-white/[0.03] dark:to-brand-500/[0.06] dark:hover:border-brand-500/40"
                  >
                    <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white text-xl shadow-sm ring-1 ring-stone-200/70 dark:bg-white/10 dark:ring-white/10">
                      {acc.emoji}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="flex items-center gap-1.5 text-sm font-bold text-stone-900 dark:text-white">
                        {acc.name}
                        <span className="rounded-md bg-stone-100 px-1.5 py-px text-[10px] font-semibold text-stone-600 dark:bg-white/10 dark:text-stone-300">
                          {acc.diet}
                        </span>
                      </span>
                      <span className="block truncate text-xs text-stone-500 dark:text-stone-400">
                        {acc.city} · {acc.note}
                      </span>
                    </span>
                    {demoLoading === acc.email ? (
                      <span className="h-4 w-4 animate-spin rounded-full border-2 border-brand-500 border-t-transparent" />
                    ) : (
                      <ArrowRight className="h-4 w-4 text-stone-300 transition group-hover:translate-x-0.5 group-hover:text-brand-500" />
                    )}
                  </button>
                ))}
              </div>
              <div className="my-5 flex items-center gap-3 text-[11px] font-semibold uppercase tracking-wider text-stone-400">
                <span className="h-px flex-1 bg-stone-200 dark:bg-white/10" />
                or with email
                <span className="h-px flex-1 bg-stone-200 dark:bg-white/10" />
              </div>
            </div>
          )}

          {error && (
            <div className="mt-4 animate-slide-up rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-800 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className={cn("space-y-5", mode === "signup" && "mt-5")}>
            <FormSection title="Account" icon={<User className="h-3.5 w-3.5" />}>
              {mode === "signup" && (
                <div>
                  <Label htmlFor="auth-name">Full name</Label>
                  <Input
                    id="auth-name"
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="e.g. Priya Sharma"
                    leftIcon={<User className="h-4 w-4" />}
                    autoComplete="name"
                  />
                </div>
              )}
              <div>
                <Label htmlFor="auth-email">Email</Label>
                <Input
                  id="auth-email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  leftIcon={<Mail className="h-4 w-4" />}
                  autoComplete="email"
                />
              </div>
              <div>
                <Label htmlFor="auth-password">
                  Password {mode === "signup" && <span className="font-normal text-stone-400">(min 8 characters)</span>}
                </Label>
                <Input
                  id="auth-password"
                  type={showPassword ? "text" : "password"}
                  required
                  minLength={mode === "signup" ? 8 : 1}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  leftIcon={<Lock className="h-4 w-4" />}
                  autoComplete={mode === "signup" ? "new-password" : "current-password"}
                  rightSlot={
                    <button
                      type="button"
                      onClick={() => setShowPassword((s) => !s)}
                      aria-label={showPassword ? "Hide password" : "Show password"}
                      className="rounded-lg p-1.5 text-stone-400 hover:bg-stone-100 hover:text-stone-700 dark:hover:bg-white/10"
                    >
                      {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  }
                />
              </div>
            </FormSection>

            {mode === "signup" && (
              <>
                <FormSection title="Delivery" icon={<MapPin className="h-3.5 w-3.5" />}>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <Label htmlFor="auth-city">City</Label>
                      <Select id="auth-city" value={city} onChange={(e) => setCity(e.target.value)}>
                        {CITIES.map((c) => (
                          <option key={c} value={c}>
                            {c}
                          </option>
                        ))}
                      </Select>
                    </div>
                    <div>
                      <Label htmlFor="auth-budget">Default budget</Label>
                      <Input
                        id="auth-budget"
                        type="number"
                        min={50}
                        max={50000}
                        value={defaultBudget}
                        onChange={(e) => setDefaultBudget(Number(e.target.value))}
                        leftIcon={<IndianRupee className="h-4 w-4" />}
                      />
                    </div>
                  </div>
                  <div>
                    <Label htmlFor="auth-address">Delivery address</Label>
                    <Input
                      id="auth-address"
                      required
                      value={address}
                      onChange={(e) => setAddress(e.target.value)}
                      placeholder="Flat 4B, 100 Feet Road, Indiranagar"
                      leftIcon={<MapPin className="h-4 w-4" />}
                      autoComplete="street-address"
                    />
                  </div>
                </FormSection>

                <FormSection title="Diet & allergens" icon={<ShieldCheck className="h-3.5 w-3.5" />}>
                  <DietPicker value={diet} onChange={setDiet} />
                  <div>
                    <Label>Allergens to block</Label>
                    <AllergenPicker value={allergens} onChange={setAllergens} />
                  </div>
                </FormSection>
              </>
            )}

            <Button type="submit" size="lg" fullWidth loading={submitting} rightIcon={<ArrowRight className="h-4 w-4" />}>
              {mode === "login" ? "Sign in" : "Create account"}
            </Button>
            <p className="text-center text-xs text-stone-500 dark:text-stone-400">
              {mode === "login" ? "New to Twiggy? " : "Already have an account? "}
              <button
                type="button"
                onClick={() => switchMode(mode === "login" ? "signup" : "login")}
                className="font-semibold text-brand-600 hover:underline dark:text-brand-400"
              >
                {mode === "login" ? "Create a profile" : "Sign in"}
              </button>
            </p>
          </form>
        </div>
      </div>
    </Modal>
  );
}
