import {
  useEffect,
  useRef,
  useState,
  type ClipboardEvent,
  type FormEvent,
  type KeyboardEvent,
} from "react";
import {
  ArrowLeft,
  ArrowRight,
  Ban,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
  Lock,
  Mail,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  User,
  Utensils,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import {
  confirmPasswordReset,
  getGoogleAuthStartUrl,
  requestPasswordReset,
  requestSignupOtp,
  verifySignupOtp,
} from "../lib/api";
import { cn } from "../lib/cn";
import { firstName } from "../lib/format";
import { Button } from "./ui/Button";
import { Input, Label } from "./ui/Field";
import { Logo } from "./ui/Food";
import { CloseButton, Modal } from "./ui/Modal";

export type AuthMode = "login" | "signup";
type AuthView = "login" | "signup_form" | "signup_otp" | "reset_request" | "reset_confirm";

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

function GoogleMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={cn("h-4 w-4 shrink-0", className)} aria-hidden="true">
      <path
        fill="#4285F4"
        d="M23.49 12.27c0-.79-.07-1.54-.2-2.27H12v4.3h6.45a5.52 5.52 0 0 1-2.39 3.62v3h3.87c2.26-2.08 3.56-5.15 3.56-8.65z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.07 7.93-2.9l-3.87-3c-1.07.72-2.45 1.15-4.06 1.15-3.12 0-5.77-2.11-6.71-4.95H1.29v3.1A12 12 0 0 0 12 24z"
      />
      <path
        fill="#FBBC05"
        d="M5.29 14.3a7.2 7.2 0 0 1 0-4.6V6.6H1.29a12 12 0 0 0 0 10.8l4-3.1z"
      />
      <path
        fill="#EA4335"
        d="M12 4.75c1.76 0 3.34.61 4.58 1.8l3.44-3.44C17.95 1.19 15.24 0 12 0A12 12 0 0 0 1.29 6.6l4 3.1C6.23 6.86 8.88 4.75 12 4.75z"
      />
    </svg>
  );
}

function OtpDigitBoxes({
  value,
  onChange,
  disabled,
}: {
  value: string;
  onChange: (next: string) => void;
  disabled?: boolean;
}) {
  const inputsRef = useRef<Array<HTMLInputElement | null>>([]);
  const digits = Array.from({ length: 6 }, (_, i) => value[i] ?? "");

  const updateAt = (index: number, raw: string) => {
    const onlyDigits = raw.replace(/\D/g, "");
    if (!onlyDigits) {
      const next = digits.map((d, i) => (i === index ? "" : d)).join("");
      onChange(next);
      return;
    }
    const nextDigits = [...digits];
    for (let offset = 0; offset < onlyDigits.length && index + offset < 6; offset += 1) {
      nextDigits[index + offset] = onlyDigits[offset];
    }
    onChange(nextDigits.join(""));
    const nextFocus = Math.min(5, index + onlyDigits.length);
    inputsRef.current[nextFocus]?.focus();
  };

  const handleKeyDown = (index: number, e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Backspace" && !digits[index] && index > 0) {
      e.preventDefault();
      const nextDigits = [...digits];
      nextDigits[index - 1] = "";
      onChange(nextDigits.join(""));
      inputsRef.current[index - 1]?.focus();
    } else if (e.key === "ArrowLeft" && index > 0) {
      inputsRef.current[index - 1]?.focus();
    } else if (e.key === "ArrowRight" && index < 5) {
      inputsRef.current[index + 1]?.focus();
    }
  };

  const handlePaste = (e: ClipboardEvent<HTMLInputElement>) => {
    const pasted = e.clipboardData.getData("text").replace(/\D/g, "").slice(0, 6);
    if (pasted) {
      e.preventDefault();
      onChange(pasted);
      inputsRef.current[Math.min(5, pasted.length - 1)]?.focus();
    }
  };

  return (
    <div className="grid grid-cols-6 gap-2" aria-label="6-digit verification code">
      {digits.map((digit, idx) => (
        <input
          key={idx}
          ref={(el) => {
            inputsRef.current[idx] = el;
          }}
          type="text"
          inputMode="numeric"
          autoComplete={idx === 0 ? "one-time-code" : "off"}
          maxLength={6}
          disabled={disabled}
          value={digit}
          onChange={(e) => updateAt(idx, e.target.value)}
          onKeyDown={(e) => handleKeyDown(idx, e)}
          onPaste={handlePaste}
          aria-label={`Digit ${idx + 1}`}
          className={cn(
            "h-13 w-full rounded-xl border text-center font-mono text-xl font-extrabold transition focus:outline-none focus:ring-4",
            digit
              ? "border-brand-400 bg-brand-50/40 text-stone-900 focus:ring-brand-500/20 dark:border-brand-500/60 dark:bg-brand-500/10 dark:text-white"
              : "border-stone-200 bg-white text-stone-900 focus:border-brand-400 focus:ring-brand-500/15 dark:border-white/10 dark:bg-white/[0.04] dark:text-white"
          )}
        />
      ))}
    </div>
  );
}

function passwordStrength(pw: string): { score: number; label: string; color: string } {
  if (!pw) return { score: 0, label: "", color: "bg-stone-200" };
  let score = 0;
  if (pw.length >= 8) score += 1;
  if (pw.length >= 12) score += 1;
  if (/[A-Z]/.test(pw) && /[a-z]/.test(pw)) score += 1;
  if (/\d/.test(pw) || /[^A-Za-z0-9]/.test(pw)) score += 1;
  if (score <= 1) return { score: 1, label: "Weak", color: "bg-red-500" };
  if (score === 2) return { score: 2, label: "Fair", color: "bg-amber-500" };
  if (score === 3) return { score: 3, label: "Good", color: "bg-emerald-500" };
  return { score: 4, label: "Strong", color: "bg-emerald-600" };
}

export function AuthModal({ isOpen, onClose, initialMode = "login" }: AuthModalProps) {
  const { login, setSession, authProviders } = useAuth();
  const toast = useToast();

  const [view, setView] = useState<AuthView>(initialMode === "signup" ? "signup_form" : "login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  const [otpCode, setOtpCode] = useState("");
  const [otpNotice, setOtpNotice] = useState<string | null>(null);
  const [resendCooldown, setResendCooldown] = useState(0);

  const [submitting, setSubmitting] = useState(false);
  const [resending, setResending] = useState(false);
  const [demoLoading, setDemoLoading] = useState<string | null>(null);
  const [googleRedirecting, setGoogleRedirecting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen) {
      setView(initialMode === "signup" ? "signup_form" : "login");
      setError(null);
      setOtpCode("");
      setOtpNotice(null);
      setGoogleRedirecting(false);
    }
  }, [isOpen, initialMode]);

  useEffect(() => {
    if (resendCooldown <= 0) return;
    const timer = window.setInterval(() => {
      setResendCooldown((prev) => (prev > 1 ? prev - 1 : 0));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [resendCooldown]);

  const activeTab: AuthMode =
    view === "signup_form" || view === "signup_otp" ? "signup" : "login";
  const googleEnabled = authProviders?.google_enabled ?? false;
  const strength = passwordStrength(view === "reset_confirm" ? newPassword : password);

  const switchTab = (next: AuthMode) => {
    setView(next === "signup" ? "signup_form" : "login");
    setError(null);
    setOtpCode("");
    setOtpNotice(null);
  };

  const handleGoogleContinue = () => {
    setError(null);
    setGoogleRedirecting(true);
    window.location.assign(getGoogleAuthStartUrl());
  };

  const demoLogin = async (demoEmail: string) => {
    setError(null);
    setDemoLoading(demoEmail);
    try {
      await login({ email: demoEmail, password: DEMO_PASSWORD });
      const account = DEMO_ACCOUNTS.find((d) => d.email === demoEmail);
      toast.success(`Welcome, ${account?.name ?? "friend"}!`, {
        description: "Your guardrails are active.",
      });
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Demo login failed");
    } finally {
      setDemoLoading(null);
    }
  };

  const handleLoginSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const signedIn = await login({ email, password });
      toast.success(`Welcome back, ${firstName(signedIn.name)}!`, {
        description: "Signed in successfully.",
      });
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  };

  const handleSignupRequestOtp = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res = await requestSignupOtp({
        email: email.trim(),
        password,
        name: name.trim() || undefined,
      });
      setOtpCode("");
      setOtpNotice(res.message);
      setResendCooldown(res.resend_cooldown_seconds);
      setView("signup_otp");
      toast.info("Verification code sent", { description: res.message });
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not send verification code");
    } finally {
      setSubmitting(false);
    }
  };

  const handleVerifySignupOtp = async (e?: FormEvent) => {
    e?.preventDefault();
    if (otpCode.length !== 6) {
      setError("Please enter the complete 6-digit verification code.");
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      const auth = await verifySignupOtp({ email: email.trim(), otp_code: otpCode });
      setSession(auth);
      toast.success("Email verified!", {
        description: "Now personalize your diet, allergies & preferences in seconds.",
      });
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not verify code");
    } finally {
      setSubmitting(false);
    }
  };

  const handleResendSignupOtp = async () => {
    if (resendCooldown > 0 || resending) return;
    setError(null);
    setResending(true);
    try {
      const res = await requestSignupOtp({
        email: email.trim(),
        password,
        name: name.trim() || undefined,
      });
      setOtpCode("");
      setOtpNotice(res.message);
      setResendCooldown(res.resend_cooldown_seconds);
      toast.info("New code sent", { description: res.message });
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not resend code");
    } finally {
      setResending(false);
    }
  };

  const handleResetRequest = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res = await requestPasswordReset({ email: email.trim() });
      setOtpCode("");
      setNewPassword("");
      setOtpNotice(res.message);
      setResendCooldown(res.resend_cooldown_seconds);
      setView("reset_confirm");
      toast.info("Reset code sent", { description: res.message });
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not send password reset code");
    } finally {
      setSubmitting(false);
    }
  };

  const handleResendResetOtp = async () => {
    if (resendCooldown > 0 || resending) return;
    setError(null);
    setResending(true);
    try {
      const res = await requestPasswordReset({ email: email.trim() });
      setOtpCode("");
      setOtpNotice(res.message);
      setResendCooldown(res.resend_cooldown_seconds);
      toast.info("New reset code sent", { description: res.message });
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not resend password reset code");
    } finally {
      setResending(false);
    }
  };

  const handleResetConfirm = async (e: FormEvent) => {
    e.preventDefault();
    if (otpCode.length !== 6) {
      setError("Please enter the 6-digit reset code from your email.");
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      const auth = await confirmPasswordReset({
        email: email.trim(),
        otp_code: otpCode,
        new_password: newPassword,
      });
      setSession(auth);
      toast.success("Password updated!", { description: "You're now signed in." });
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not reset password");
    } finally {
      setSubmitting(false);
    }
  };

  const heading =
    view === "login"
      ? "Welcome back"
      : view === "signup_form"
        ? "Create your account"
        : view === "signup_otp"
          ? "Verify your email"
          : view === "reset_request"
            ? "Reset your password"
            : "Enter reset code";

  const subheading =
    view === "login"
      ? "Sign in to keep ordering with your guardrails active."
      : view === "signup_form"
        ? "Zero forms upfront — verify your email first, then tell Genie your tastes."
        : view === "signup_otp"
          ? `Enter the 6-digit code we emailed to ${email.trim()}.`
          : view === "reset_request"
            ? "We'll email you a 6-digit one-time code via Resend."
            : `Enter the 6-digit code sent to ${email.trim()} and choose a new password.`;

  return (
    <Modal open={isOpen} onClose={onClose} labelledBy="auth-title" className="sm:max-w-4xl">
      <div className="grid md:grid-cols-[0.88fr_1.12fr]">
        {/* Brand panel */}
        <aside className="relative hidden overflow-hidden bg-brand-gradient p-8 text-white md:flex md:flex-col md:justify-between">
          <div className="absolute -right-16 -top-16 h-56 w-56 rounded-full bg-white/15 blur-2xl" />
          <div className="absolute -bottom-20 -left-10 h-64 w-64 rounded-full bg-rose-900/25 blur-3xl" />
          <div className="relative">
            <div className="inline-flex items-center gap-2 rounded-full bg-white/15 px-3 py-1 text-xs font-semibold backdrop-blur">
              <Sparkles className="h-3.5 w-3.5" /> Frictionless & verified
            </div>
            <h2 className="mt-5 text-3xl font-extrabold leading-tight">
              Sign in fast.
              <br />
              Personalize with AI.
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-white/85">
              Start with Google or verified email OTP — no long signup forms. Right after sign-in,
              describe your allergies, health goals, and cravings in one paragraph or use a quick form.
            </p>
          </div>
          <ul className="relative mt-8 space-y-3 text-sm">
            {[
              { icon: <Ban className="h-4 w-4" />, text: "Allergens & health rules checked in code" },
              { icon: <Utensils className="h-4 w-4" />, text: "Gemini AI auto-reads your food profile" },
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

        {/* Auth content panel */}
        <div className="relative p-6 sm:p-8">
          <CloseButton onClick={onClose} className="absolute right-4 top-4" label="Close sign in" />
          <Logo size="sm" className="md:hidden" />

          <h2 id="auth-title" className="mt-4 text-2xl font-extrabold text-stone-900 md:mt-0 dark:text-white">
            {heading}
          </h2>
          <p className="mt-1 text-sm text-stone-500 dark:text-stone-400">{subheading}</p>

          {/* Segmented tabs (hidden during OTP / reset sub-steps) */}
          {(view === "login" || view === "signup_form") && (
            <div className="relative mt-5 grid grid-cols-2 rounded-2xl bg-stone-100 p-1 text-sm font-semibold dark:bg-white/[0.05]">
              <span
                className={cn(
                  "absolute inset-y-1 left-1 w-[calc(50%-4px)] rounded-xl bg-white shadow-sm transition-transform duration-300 dark:bg-white/10",
                  activeTab === "signup" && "translate-x-full"
                )}
              />
              {(["login", "signup"] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => switchTab(m)}
                  className={cn(
                    "relative z-10 rounded-xl py-2 transition-colors",
                    activeTab === m
                      ? "text-stone-900 dark:text-white"
                      : "text-stone-500 hover:text-stone-800 dark:text-stone-400"
                  )}
                >
                  {m === "login" ? "Sign in" : "Create account"}
                </button>
              ))}
            </div>
          )}

          {/* Continue with Google primary CTA */}
          {(view === "login" || view === "signup_form") && (
            <div className="mt-5">
              <button
                type="button"
                disabled={!googleEnabled || googleRedirecting}
                onClick={handleGoogleContinue}
                title={
                  googleEnabled
                    ? "Sign in or sign up instantly with Google OAuth 2.0"
                    : "Configure GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in backend .env to enable Google Sign-In"
                }
                className={cn(
                  "flex h-11 w-full items-center justify-center gap-2.5 rounded-xl border text-sm font-bold transition",
                  googleEnabled
                    ? "border-stone-200 bg-white text-stone-800 shadow-[0_1px_3px_rgba(28,25,23,0.06)] hover:border-stone-300 hover:bg-stone-50 active:scale-[0.99] dark:border-white/15 dark:bg-white/[0.06] dark:text-white dark:hover:bg-white/[0.1]"
                    : "cursor-not-allowed border-dashed border-stone-200 bg-stone-50 text-stone-400 dark:border-white/10 dark:bg-white/[0.02] dark:text-stone-500"
                )}
              >
                {googleRedirecting ? (
                  <span className="h-4 w-4 animate-spin rounded-full border-2 border-brand-500 border-t-transparent" />
                ) : (
                  <GoogleMark />
                )}
                <span>
                  {googleRedirecting
                    ? "Redirecting to Google…"
                    : googleEnabled
                      ? "Continue with Google"
                      : "Continue with Google (Add client keys in .env)"}
                </span>
              </button>

              <div className="my-4 flex items-center gap-3 text-[11px] font-semibold uppercase tracking-wider text-stone-400">
                <span className="h-px flex-1 bg-stone-200 dark:bg-white/10" />
                or continue with email
                <span className="h-px flex-1 bg-stone-200 dark:bg-white/10" />
              </div>
            </div>
          )}

          {error && (
            <div className="mt-4 animate-slide-up rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-800 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
              {error}
            </div>
          )}

          {/* VIEW 1: LOGIN */}
          {view === "login" && (
            <div className="space-y-5">
              <form onSubmit={handleLoginSubmit} className="space-y-4">
                <div>
                  <Label htmlFor="login-email">Email</Label>
                  <Input
                    id="login-email"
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
                  <div className="mb-1.5 flex items-center justify-between">
                    <Label htmlFor="login-password" className="mb-0">
                      Password
                    </Label>
                    <button
                      type="button"
                      onClick={() => {
                        setError(null);
                        setView("reset_request");
                      }}
                      className="text-xs font-semibold text-brand-600 hover:underline dark:text-brand-400"
                    >
                      Forgot password?
                    </button>
                  </div>
                  <Input
                    id="login-password"
                    type={showPassword ? "text" : "password"}
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••"
                    leftIcon={<Lock className="h-4 w-4" />}
                    autoComplete="current-password"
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
                <Button type="submit" size="lg" fullWidth loading={submitting} rightIcon={<ArrowRight className="h-4 w-4" />}>
                  Sign in
                </Button>
              </form>

              {/* Compact one-click demo accounts */}
              <div className="border-t border-stone-200/80 pt-4 dark:border-white/10">
                <p className="mb-2 text-[11px] font-bold uppercase tracking-[0.12em] text-stone-400">
                  Instant demo accounts
                </p>
                <div className="grid gap-2 sm:grid-cols-2">
                  {DEMO_ACCOUNTS.map((acc) => (
                    <button
                      key={acc.email}
                      type="button"
                      disabled={demoLoading !== null}
                      onClick={() => demoLogin(acc.email)}
                      className="group flex items-center gap-2.5 rounded-2xl border border-stone-200 bg-gradient-to-br from-white to-brand-50/40 p-2.5 text-left transition-all hover:-translate-y-0.5 hover:border-brand-300 disabled:opacity-60 dark:border-white/10 dark:from-white/[0.03] dark:to-brand-500/[0.06] dark:hover:border-brand-500/40"
                    >
                      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white text-lg shadow-xs ring-1 ring-stone-200/70 dark:bg-white/10 dark:ring-white/10">
                        {acc.emoji}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="flex items-center gap-1 text-xs font-bold text-stone-900 dark:text-white">
                          {acc.name}
                          <span className="rounded bg-stone-100 px-1 py-px text-[10px] font-semibold text-stone-600 dark:bg-white/10 dark:text-stone-300">
                            {acc.diet}
                          </span>
                        </span>
                        <span className="block truncate text-[11px] text-stone-500 dark:text-stone-400">
                          {acc.city} · {acc.note}
                        </span>
                      </span>
                      {demoLoading === acc.email ? (
                        <span className="h-4 w-4 animate-spin rounded-full border-2 border-brand-500 border-t-transparent" />
                      ) : (
                        <ArrowRight className="h-3.5 w-3.5 text-stone-300 transition group-hover:translate-x-0.5 group-hover:text-brand-500" />
                      )}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* VIEW 2: ZERO-FORM SIGNUP (STEP 1) */}
          {view === "signup_form" && (
            <form onSubmit={handleSignupRequestOtp} className="space-y-4">
              <div>
                <Label htmlFor="signup-name">
                  Name <span className="font-normal text-stone-400">(optional)</span>
                </Label>
                <Input
                  id="signup-name"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Priya Sharma"
                  leftIcon={<User className="h-4 w-4" />}
                  autoComplete="name"
                />
              </div>
              <div>
                <Label htmlFor="signup-email">Email address</Label>
                <Input
                  id="signup-email"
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
                <Label htmlFor="signup-password">
                  Password <span className="font-normal text-stone-400">(min 8 characters)</span>
                </Label>
                <Input
                  id="signup-password"
                  type={showPassword ? "text" : "password"}
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Create a strong password"
                  leftIcon={<Lock className="h-4 w-4" />}
                  autoComplete="new-password"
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
                {password.length > 0 && (
                  <div className="mt-2 flex items-center gap-2">
                    <div className="grid flex-1 grid-cols-4 gap-1">
                      {[1, 2, 3, 4].map((step) => (
                        <span
                          key={step}
                          className={cn(
                            "h-1 rounded-full transition-colors",
                            step <= strength.score ? strength.color : "bg-stone-200 dark:bg-white/10"
                          )}
                        />
                      ))}
                    </div>
                    <span className="text-[11px] font-semibold text-stone-500 dark:text-stone-400">
                      {strength.label}
                    </span>
                  </div>
                )}
              </div>

              <div className="rounded-2xl border border-brand-200/70 bg-brand-50/50 px-3.5 py-2.5 text-xs text-stone-600 dark:border-brand-500/25 dark:bg-brand-500/10 dark:text-stone-300">
                <strong className="font-semibold text-brand-700 dark:text-brand-300">Next step:</strong>{" "}
                We&apos;ll send a 6-digit OTP to verify your email, then let you set your city, diet,
                allergies &amp; health preferences via <strong>Gemini AI</strong> or a quick form.
              </div>

              <Button type="submit" size="lg" fullWidth loading={submitting} rightIcon={<ArrowRight className="h-4 w-4" />}>
                Send verification code
              </Button>
            </form>
          )}

          {/* VIEW 3: SIGNUP OTP VERIFICATION (STEP 2) */}
          {view === "signup_otp" && (
            <form onSubmit={handleVerifySignupOtp} className="mt-5 space-y-5">
              {otpNotice && (
                <div className="flex items-start gap-2.5 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-200">
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
                  <span>{otpNotice}</span>
                </div>
              )}

              <div>
                <Label>6-digit verification code</Label>
                <OtpDigitBoxes value={otpCode} onChange={setOtpCode} disabled={submitting} />
              </div>

              <Button
                type="submit"
                size="lg"
                fullWidth
                loading={submitting}
                disabled={otpCode.length !== 6}
                rightIcon={<ArrowRight className="h-4 w-4" />}
              >
                Verify email &amp; continue
              </Button>

              <div className="flex items-center justify-between text-xs">
                <button
                  type="button"
                  onClick={() => {
                    setError(null);
                    setView("signup_form");
                  }}
                  className="inline-flex items-center gap-1 font-semibold text-stone-500 hover:text-stone-800 dark:text-stone-400 dark:hover:text-white"
                >
                  <ArrowLeft className="h-3.5 w-3.5" /> Change email
                </button>

                <button
                  type="button"
                  disabled={resendCooldown > 0 || resending}
                  onClick={() => void handleResendSignupOtp()}
                  className="inline-flex items-center gap-1 font-semibold text-brand-600 disabled:cursor-not-allowed disabled:text-stone-400 dark:text-brand-400"
                >
                  <RefreshCw className={cn("h-3.5 w-3.5", resending && "animate-spin")} />
                  {resendCooldown > 0 ? `Resend in ${resendCooldown}s` : "Resend code"}
                </button>
              </div>
            </form>
          )}

          {/* VIEW 4: PASSWORD RESET REQUEST */}
          {view === "reset_request" && (
            <form onSubmit={handleResetRequest} className="mt-5 space-y-4">
              <div>
                <Label htmlFor="reset-email">Account email</Label>
                <Input
                  id="reset-email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  leftIcon={<Mail className="h-4 w-4" />}
                  autoComplete="email"
                />
              </div>
              <Button type="submit" size="lg" fullWidth loading={submitting} rightIcon={<KeyRound className="h-4 w-4" />}>
                Send reset OTP
              </Button>
              <button
                type="button"
                onClick={() => {
                  setError(null);
                  setView("login");
                }}
                className="inline-flex items-center gap-1 text-xs font-semibold text-stone-500 hover:text-stone-800 dark:text-stone-400 dark:hover:text-white"
              >
                <ArrowLeft className="h-3.5 w-3.5" /> Back to sign in
              </button>
            </form>
          )}

          {/* VIEW 5: PASSWORD RESET CONFIRM */}
          {view === "reset_confirm" && (
            <form onSubmit={handleResetConfirm} className="mt-5 space-y-4">
              {otpNotice && (
                <div className="rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-200">
                  {otpNotice}
                </div>
              )}
              <div>
                <Label>6-digit reset code</Label>
                <OtpDigitBoxes value={otpCode} onChange={setOtpCode} disabled={submitting} />
              </div>
              <div>
                <Label htmlFor="reset-new-password">New password (min 8 characters)</Label>
                <Input
                  id="reset-new-password"
                  type={showPassword ? "text" : "password"}
                  required
                  minLength={8}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="Choose a strong new password"
                  leftIcon={<Lock className="h-4 w-4" />}
                  autoComplete="new-password"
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
              <Button
                type="submit"
                size="lg"
                fullWidth
                loading={submitting}
                disabled={otpCode.length !== 6 || newPassword.length < 8}
                rightIcon={<ArrowRight className="h-4 w-4" />}
              >
                Update password &amp; sign in
              </Button>
              <div className="flex items-center justify-between text-xs">
                <button
                  type="button"
                  onClick={() => {
                    setError(null);
                    setView("login");
                  }}
                  className="inline-flex items-center gap-1 font-semibold text-stone-500 hover:text-stone-800 dark:text-stone-400 dark:hover:text-white"
                >
                  <ArrowLeft className="h-3.5 w-3.5" /> Back to sign in
                </button>

                <button
                  type="button"
                  disabled={resendCooldown > 0 || resending}
                  onClick={() => void handleResendResetOtp()}
                  className="inline-flex items-center gap-1 font-semibold text-brand-600 disabled:cursor-not-allowed disabled:text-stone-400 dark:text-brand-400"
                >
                  <RefreshCw className={cn("h-3.5 w-3.5", resending && "animate-spin")} />
                  {resendCooldown > 0 ? `Resend in ${resendCooldown}s` : "Resend code"}
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </Modal>
  );
}
