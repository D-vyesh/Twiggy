import { useEffect, useState } from "react";
import { Users } from "lucide-react";
import { AuthModal, type AuthMode } from "./components/AuthModal";
import { OnboardingModal } from "./components/OnboardingModal";
import { ProfileDrawer } from "./components/ProfileDrawer";
import { Logo } from "./components/ui/Food";
import { useAuth } from "./context/AuthContext";
import { useToast } from "./context/ToastContext";
import { fetchHealth } from "./lib/api";
import { firstName } from "./lib/format";
import type { HealthStatus } from "./lib/types";
import { Landing } from "./pages/Landing";
import { Workspace } from "./pages/Workspace";

const PENDING_GROUP_KEY = "twiggy_pending_group_code";

function readInitialGroupCode(): string | null {
  try {
    const params = new URLSearchParams(window.location.search);
    const fromQuery = params.get("group")?.trim().toUpperCase();
    if (fromQuery) {
      window.sessionStorage.setItem(PENDING_GROUP_KEY, fromQuery);
      params.delete("group");
      const nextSearch = params.toString();
      const nextUrl = `${window.location.pathname}${nextSearch ? `?${nextSearch}` : ""}${window.location.hash}`;
      window.history.replaceState(null, "", nextUrl);
      return fromQuery;
    }
    return window.sessionStorage.getItem(PENDING_GROUP_KEY);
  } catch {
    return null;
  }
}

export default function App() {
  const {
    user,
    loading: authLoading,
    oauthError,
    oauthWelcomeName,
    clearOauthError,
    clearOauthWelcome,
  } = useAuth();
  const toast = useToast();
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [authMode, setAuthMode] = useState<AuthMode>("login");
  const [profileOpen, setProfileOpen] = useState(false);
  const [pendingGroupCode, setPendingGroupCode] = useState<string | null>(readInitialGroupCode);

  useEffect(() => {
    if (!oauthError) return;
    toast.error("Google sign-in didn't finish", { description: oauthError });
    clearOauthError();
  }, [oauthError, clearOauthError, toast]);

  useEffect(() => {
    if (!oauthWelcomeName || !user) return;
    const verifiedNote =
      user.auth_provider === "both"
        ? "Signed in with Google + Email verified."
        : user.onboarding_completed
          ? "Signed in with Google."
          : "Signed in with Google — complete 1 quick setup step.";
    toast.success(`Welcome, ${firstName(oauthWelcomeName)}!`, {
      description: verifiedNote,
    });
    clearOauthWelcome();
  }, [oauthWelcomeName, user, clearOauthWelcome, toast]);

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

  const openAuth = (mode: AuthMode) => {
    setAuthMode(mode);
    setAuthModalOpen(true);
  };

  const clearPendingGroupCode = () => {
    setPendingGroupCode(null);
    try {
      window.sessionStorage.removeItem(PENDING_GROUP_KEY);
    } catch {
      /* ignore */
    }
  };

  if (authLoading) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-4">
        <Logo size="lg" />
        <div className="flex items-center gap-1.5">
          <span className="h-2 w-2 animate-bounce rounded-full bg-brand-500 [animation-delay:-0.25s]" />
          <span className="h-2 w-2 animate-bounce rounded-full bg-brand-500 [animation-delay:-0.12s]" />
          <span className="h-2 w-2 animate-bounce rounded-full bg-brand-500" />
        </div>
      </div>
    );
  }

  // Brand-new users (Google OAuth or Email+OTP) complete dual-pipeline onboarding before Workspace
  if (user && !user.onboarding_completed) {
    return <OnboardingModal />;
  }

  return (
    <>
      {!user && pendingGroupCode && (
        <div className="sticky top-0 z-50 border-b border-brand-200 bg-brand-50/95 px-4 py-2.5 text-center text-xs font-semibold text-brand-900 backdrop-blur dark:border-brand-500/30 dark:bg-brand-500/20 dark:text-brand-100">
          <span className="inline-flex flex-wrap items-center justify-center gap-2">
            <Users className="h-4 w-4 text-brand-600 dark:text-brand-300" />
            <span>
              You&apos;re invited to Twiggy Group Order{" "}
              <code className="rounded bg-white px-1.5 py-0.5 font-mono font-bold text-brand-700 dark:bg-black/30 dark:text-brand-200">
                {pendingGroupCode}
              </code>
              ! Sign in or sign up to add your dishes with automatic merged diet &amp; allergen guardrails.
            </span>
            <button
              type="button"
              onClick={() => openAuth("login")}
              className="rounded-lg bg-brand-gradient px-2.5 py-1 text-[11px] font-bold text-white shadow-xs"
            >
              Sign in to join
            </button>
          </span>
        </div>
      )}

      {user ? (
        <Workspace
          health={health}
          healthError={healthError}
          onOpenProfile={() => setProfileOpen(true)}
          pendingGroupCode={pendingGroupCode}
          onConsumePendingGroupCode={clearPendingGroupCode}
        />
      ) : (
        <Landing health={health} onAuth={openAuth} />
      )}

      <AuthModal
        isOpen={authModalOpen}
        initialMode={authMode}
        onClose={() => setAuthModalOpen(false)}
      />
      <ProfileDrawer isOpen={profileOpen} onClose={() => setProfileOpen(false)} />
    </>
  );
}
