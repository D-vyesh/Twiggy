import type {
  AuthResponse,
  HealthStatus,
  LoginPayload,
  ProfileUpdatePayload,
  SignupPayload,
  UserProfile,
} from "./types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export class ApiClientError extends Error {
  status: number;
  code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
  }
}

async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (response.status === 204) {
    return undefined as T;
  }

  const text = await response.text();
  let parsed: Record<string, unknown> | null = null;
  if (text) {
    try {
      parsed = JSON.parse(text) as Record<string, unknown>;
    } catch {
      parsed = null;
    }
  }

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    if (parsed) {
      if (typeof parsed.detail === "string") {
        message = parsed.detail;
      } else if (Array.isArray(parsed.detail) && parsed.detail.length > 0) {
        const first = parsed.detail[0] as { msg?: string };
        if (first?.msg) message = first.msg;
      }
    }
    const code = typeof parsed?.code === "string" ? parsed.code : undefined;
    throw new ApiClientError(message, response.status, code);
  }

  return (parsed ?? {}) as T;
}

export async function fetchHealth(): Promise<HealthStatus> {
  return apiRequest<HealthStatus>("/health");
}

export async function signupRequest(payload: SignupPayload): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/api/auth/signup", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function loginRequest(payload: LoginPayload): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function logoutRequest(token: string): Promise<void> {
  return apiRequest<void>("/api/auth/logout", { method: "POST" }, token);
}

export async function fetchMe(token: string): Promise<UserProfile> {
  return apiRequest<UserProfile>("/api/auth/me", { method: "GET" }, token);
}

export async function updateProfileRequest(
  token: string,
  payload: ProfileUpdatePayload
): Promise<UserProfile> {
  return apiRequest<UserProfile>(
    "/api/profile",
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    },
    token
  );
}
