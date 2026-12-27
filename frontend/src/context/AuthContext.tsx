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

// Module-level capture & in-flight exchange deduplication so React 19 StrictMode's
// double-mount (mount -> cleanup -> remount) never drops or replays a single-use oauth_code.
let cachedInitialOAuth: InitialOAuthParams | null = null;
const inFlightOAuthExchanges = new Map<string, Promise<AuthResponse>>();

function getInitialOAuthParams(): InitialOAuthParams {
  if (cachedInitialOAuth !== null) {
    return cachedInitialOAuth;
  }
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
    cachedInitialOAuth = { oauthCode, authError };
  } catch {
    cachedInitialOAuth = { oauthCode: null, authError: null };
  }
  return cachedInitialOAuth;
}

function exchangeGoogleCodeOnce(code: string): Promise<AuthResponse> {
  const existing = inFlightOAuthExchanges.get(code);
  if (existing) return existing;
  const promise = exchangeGoogleCode(code);
  inFlightOAuthExchanges.set(code, promise);
  return promise;
}

interface AuthContextValue {
  user: UserProfile | null;
  token: string | null;
  loading: boolean;
  authProviders: AuthProviders | null;
  oauthError: string | null;
  oauthWelcomeName: string | null;
  clearOauthError: () => void;
  clearOauthWelcome: () => void;
  setSession: (auth: AuthResponse) => void;
  login: (payload: LoginPayload) => Promise<UserProfile>;
  signup: (payload: SignupPayload) => Promise<UserProfile>;
  logout: () => Promise<void>;
  completeOnboarding: (payload: OnboardingPayload) => Promise<UserProfile>;
  updateProfile: (payload: ProfileUpdatePayload) => Promise<UserProfile>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const initialOAuth = getInitialOAuthParams();
  const hydratedTokenRef = useRef<string | null>(null);

  const [token, setToken] = useState<string | null>(() =>
    localStorage.getItem(TOKEN_STORAGE_KEY)
  );
  const [user, setUser] = useState<UserProfile | null>(null);
  const [oauthExchanging, setOauthExchanging] = useState<boolean>(() =>
    Boolean(initialOAuth.oauthCode)
  );
  const [loading, setLoading] = useState<boolean>(() =>
    Boolean(localStorage.getItem(TOKEN_STORAGE_KEY) || initialOAuth.oauthCode)
  );
  const [authProviders, setAuthProviders] = useState<AuthProviders | null>(null);
  const [oauthError, setOauthError] = useState<string | null>(() => {
    const code = initialOAuth.authError;
    if (!code) return null;
    return OAUTH_ERROR_MESSAGES[code] ?? "Could not complete Google sign-in. Please try again.";
  });
  const [oauthWelcomeName, setOauthWelcomeName] = useState<string | null>(null);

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

  // Exchange one-time Google OAuth code on mount (StrictMode-safe via exchangeGoogleCodeOnce)
  useEffect(() => {
    const code = getInitialOAuthParams().oauthCode;
    if (!code) return;

    let active = true;
    setOauthExchanging(true);
    setLoading(true);

    exchangeGoogleCodeOnce(code)
      .then((res) => {
        if (!active) return;
        cachedInitialOAuth = { oauthCode: null, authError: null };
        inFlightOAuthExchanges.delete(code);
        hydratedTokenRef.current = res.token;
        localStorage.setItem(TOKEN_STORAGE_KEY, res.token);
        setUser(res.user);
        setToken(res.token);
        setOauthError(null);
        setOauthWelcomeName(res.user.name);
        setOauthExchanging(false);
        setLoading(false);
      })
      .catch((err: unknown) => {
        if (!active) return;
        cachedInitialOAuth = { oauthCode: null, authError: null };
        inFlightOAuthExchanges.delete(code);
        setOauthError(
          err instanceof Error ? err.message : "Could not complete Google sign-in."
        );
        setOauthExchanging(false);
        setLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    // Wait for any in-flight Google OAuth code exchange before touching token/loading state
    if (oauthExchanging) return;

    let active = true;
    if (!token) {
      hydratedTokenRef.current = null;
      setUser(null);
      setLoading(false);
      return;
    }

    // Skip redundant /api/auth/me spinner flash right after login/signup/OAuth exchange
    if (hydratedTokenRef.current === token) {
      setLoading(false);
      return;
    }

    setLoading(true);
    fetchMe(token)
      .then((profile) => {
        if (active) {
          hydratedTokenRef.current = token;
          setUser(profile);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          if (err instanceof ApiClientError && err.status === 401) {
            localStorage.removeItem(TOKEN_STORAGE_KEY);
            hydratedTokenRef.current = null;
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
  }, [token, oauthExchanging]);

  const setSession = useCallback((res: AuthResponse) => {
    hydratedTokenRef.current = res.token;
    localStorage.setItem(TOKEN_STORAGE_KEY, res.token);
    setUser(res.user);
    setToken(res.token);
    setOauthError(null);
  }, []);

  const login = useCallback(async (payload: LoginPayload) => {
    const res = await loginRequest(payload);
    hydratedTokenRef.current = res.token;
    localStorage.setItem(TOKEN_STORAGE_KEY, res.token);
    setUser(res.user);
    setToken(res.token);
    return res.user;
  }, []);

  const signup = useCallback(async (payload: SignupPayload) => {
    const res = await signupRequest(payload);
    hydratedTokenRef.current = res.token;
    localStorage.setItem(TOKEN_STORAGE_KEY, res.token);
    setUser(res.user);
    setToken(res.token);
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
    hydratedTokenRef.current = null;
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
  const clearOauthWelcome = useCallback(() => setOauthWelcomeName(null), []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      token,
      loading,
      authProviders,
      oauthError,
      oauthWelcomeName,
      clearOauthError,
      clearOauthWelcome,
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
      oauthWelcomeName,
      clearOauthError,
      clearOauthWelcome,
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
