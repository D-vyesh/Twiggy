import { useEffect, useState } from "react";
import { AuthModal, type AuthMode } from "./components/AuthModal";
import { ProfileDrawer } from "./components/ProfileDrawer";
import { Logo } from "./components/ui/Food";
import { useAuth } from "./context/AuthContext";
import { fetchHealth } from "./lib/api";
import type { HealthStatus } from "./lib/types";
import { Landing } from "./pages/Landing";
import { Workspace } from "./pages/Workspace";

export default function App() {
  const { user, loading: authLoading } = useAuth();
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [authMode, setAuthMode] = useState<AuthMode>("login");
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

  const openAuth = (mode: AuthMode) => {
    setAuthMode(mode);
    setAuthModalOpen(true);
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

  return (
    <>
      {user ? (
        <Workspace
          health={health}
          healthError={healthError}
          onOpenProfile={() => setProfileOpen(true)}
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
