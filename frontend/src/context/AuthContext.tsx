import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  ApiClientError,
  completeOnboardingRequest,
  exchangeGoogleCode,
  fetchAuthProviders,
  fetchMe,
  loginRequest,
  logoutRequest,
  signupRequest,
  updateProfileRequest,
} from "../lib/api";
import type {
  AuthProviders,
  AuthResponse,
  LoginPayload,
  OnboardingPayload,
  ProfileUpdatePayload,
  SignupPayload,
  UserProfile,
} from "../lib/types";

const TOKEN_STORAGE_KEY = "twiggy_genie_bearer_token";

const OAUTH_ERROR_MESSAGES: Record<string, string> = {
  google_cancelled: "Google sign-in was cancelled. You can try again anytime.",
  oauth_state_invalid: "Google sign-in session check failed. Please try signing in again.",
  oauth_state_expired: "Google sign-in timed out. Please click Continue with Google again.",
  google_email_unverified: "Your Google account email must be verified to sign in.",
  google_email_missing: "Your Google account did not return an email address.",
  google_not_configured: "Google Sign-In is not configured on this server yet.",
  google_redirect_uri_mismatch:
    "Google OAuth redirect URI mismatch. Verify the Authorized redirect URIs in Google Cloud Console match this app URL.",
  google_token_exchange_failed:
    "Google sign-in could not exchange the authorization code. Check your Google Client Secret and redirect URI configuration.",
  google_token_invalid: "Google returned an invalid identity token. Please try signing in again.",
  google_network_error: "Could not reach Google authentication servers. Please retry in a moment.",
};

interface InitialOAuthParams {
  oauthCode: string | null;
  authError: string | null;
}

function consumeInitialOAuthParams(): InitialOAuthParams {
  try {
    const params = new URLSearchParams(window.location.search);
    const oauthCode = params.get("oauth_code")?.trim() || null;
    const authError = params.get("auth_error")?.trim() || null;
    if (oauthCode || authError) {
      params.delete("oauth_code");
      params.delete("auth_error");
      const nextSearch = params.toString();
      const nextUrl = `${window.location.pathname}${nextSearch ? `?${nextSearch}` : ""}${window.location.hash}`;
      window.history.replaceState(null, "", nextUrl);
    }
    return { oauthCode, authError };
  } catch {
    return { oauthCode: null, authError: null };
  }
}

interface AuthContextValue {
  user: UserProfile | null;
  token: string | null;
  loading: boolean;
  authProviders: AuthProviders | null;
  oauthError: string | null;
  clearOauthError: () => void;
  setSession: (auth: AuthResponse) => void;
  login: (payload: LoginPayload) => Promise<UserProfile>;
  signup: (payload: SignupPayload) => Promise<UserProfile>;
  logout: () => Promise<void>;
  completeOnboarding: (payload: OnboardingPayload) => Promise<UserProfile>;
  updateProfile: (payload: ProfileUpdatePayload) => Promise<UserProfile>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const initialOAuthRef = useRef<InitialOAuthParams | null>(null);
  if (initialOAuthRef.current === null) {
    initialOAuthRef.current = consumeInitialOAuthParams();
  }

  const [token, setToken] = useState<string | null>(() =>
    localStorage.getItem(TOKEN_STORAGE_KEY)
  );
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState<boolean>(() =>
    Boolean(localStorage.getItem(TOKEN_STORAGE_KEY) || initialOAuthRef.current?.oauthCode)
  );
  const [authProviders, setAuthProviders] = useState<AuthProviders | null>(null);
  const [oauthError, setOauthError] = useState<string | null>(() => {
    const code = initialOAuthRef.current?.authError;
    if (!code) return null;
    return OAUTH_ERROR_MESSAGES[code] ?? "Could not complete Google sign-in. Please try again.";
  });

  useEffect(() => {
    let active = true;
    fetchAuthProviders()
      .then((info) => {
        if (active) setAuthProviders(info);
      })
      .catch(() => {
        /* ignore if offline */
      });
    return () => {
      active = false;
    };
  }, []);

  // Exchange one-time Google OAuth code on mount if present
  useEffect(() => {
    const code = initialOAuthRef.current?.oauthCode;
    if (!code) return;
    initialOAuthRef.current = { oauthCode: null, authError: null };

    let active = true;
    setLoading(true);
    exchangeGoogleCode(code)
      .then((res) => {
        if (!active) return;
        localStorage.setItem(TOKEN_STORAGE_KEY, res.token);
        setToken(res.token);
        setUser(res.user);
        setOauthError(null);
      })
      .catch((err: unknown) => {
        if (!active) return;
        setOauthError(
          err instanceof Error ? err.message : "Could not complete Google sign-in."
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    if (!token) {
      if (!initialOAuthRef.current?.oauthCode) {
        setUser(null);
        setLoading(false);
      }
      return;
    }

    setLoading(true);
    fetchMe(token)
      .then((profile) => {
        if (active) {
          setUser(profile);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          if (err instanceof ApiClientError && err.status === 401) {
            localStorage.removeItem(TOKEN_STORAGE_KEY);
            setToken(null);
          }
          setUser(null);
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [token]);

  const setSession = useCallback((res: AuthResponse) => {
    localStorage.setItem(TOKEN_STORAGE_KEY, res.token);
    setToken(res.token);
    setUser(res.user);
    setOauthError(null);
  }, []);

  const login = useCallback(async (payload: LoginPayload) => {
    const res = await loginRequest(payload);
    localStorage.setItem(TOKEN_STORAGE_KEY, res.token);
    setToken(res.token);
    setUser(res.user);
    return res.user;
  }, []);

  const signup = useCallback(async (payload: SignupPayload) => {
    const res = await signupRequest(payload);
    localStorage.setItem(TOKEN_STORAGE_KEY, res.token);
    setToken(res.token);
    setUser(res.user);
    return res.user;
  }, []);

  const logout = useCallback(async () => {
    if (token) {
      try {
        await logoutRequest(token);
      } catch {
        // Ignore network errors when clearing local session
      }
    }
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    setToken(null);
    setUser(null);
  }, [token]);

  const completeOnboarding = useCallback(
    async (payload: OnboardingPayload) => {
      if (!token) {
        throw new Error("You must be signed in to complete onboarding.");
      }
      const updated = await completeOnboardingRequest(token, payload);
      setUser(updated);
      return updated;
    },
    [token]
  );

  const updateProfile = useCallback(
    async (payload: ProfileUpdatePayload) => {
      if (!token) {
        throw new Error("You must be signed in to update your profile.");
      }
      const updated = await updateProfileRequest(token, payload);
      setUser(updated);
      return updated;
    },
    [token]
  );

  const clearOauthError = useCallback(() => setOauthError(null), []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      token,
      loading,
      authProviders,
      oauthError,
      clearOauthError,
      setSession,
      login,
      signup,
      logout,
      completeOnboarding,
      updateProfile,
    }),
    [
      user,
      token,
      loading,
      authProviders,
      oauthError,
      clearOauthError,
      setSession,
      login,
      signup,
      logout,
      completeOnboarding,
      updateProfile,
    ]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
