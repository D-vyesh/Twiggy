import { streamSSE } from "./sse";
import type {
  AuthProviders,
  AuthResponse,
  Cart,
  ChatMessageItem,
  ChatSessionSummary,
  ChatTurn,
  ContextualSuggestions,
  GroupOrder,
  GroupOrderPlaced,
  GroupOrderPreview,
  GroupSafetyMode,
  HealthStatus,
  LoginPayload,
  Menu,
  OnboardingPayload,
  Order,
  OrderPreview,
  PasswordResetConfirmPayload,
  PasswordResetPayload,
  PasswordResetResponse,
  ProfileExtractResult,
  ProfileUpdatePayload,
  Restaurant,
  RestaurantFilters,
  SignupOtpPayload,
  SignupOtpResponse,
  SignupPayload,
  UserPreferences,
  UserProfile,
  VerifySignupOtpPayload,
} from "./types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export class ApiClientError extends Error {
  status: number;
  code?: string;
  details?: Record<string, unknown>;

  constructor(message: string, status: number, code?: string, details?: Record<string, unknown>) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.details = details;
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

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, { ...options, headers });
  } catch {
    throw new ApiClientError("Can't reach the Twiggy server. Check your connection.", 0, "NETWORK_ERROR");
  }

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
    const details =
      parsed?.details && typeof parsed.details === "object"
        ? (parsed.details as Record<string, unknown>)
        : undefined;
    throw new ApiClientError(message, response.status, code, details);
  }

  return (parsed ?? {}) as T;
}

function toQuery(params: Record<string, string | number | boolean | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    search.set(key, String(value));
  }
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

/* -------------------------------- System ------------------------------- */

export function fetchHealth(): Promise<HealthStatus> {
  return apiRequest<HealthStatus>("/health");
}

/* --------------------------------- Auth -------------------------------- */

export function fetchAuthProviders(): Promise<AuthProviders> {
  return apiRequest<AuthProviders>("/api/auth/providers", { method: "GET" });
}

export function getGoogleAuthStartUrl(): string {
  const origin = encodeURIComponent(window.location.origin);
  return `${API_BASE}/api/auth/google/start?origin=${origin}`;
}

export function exchangeGoogleCode(code: string): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/api/auth/google/exchange", {
    method: "POST",
    body: JSON.stringify({ code }),
  });
}

export function requestSignupOtp(payload: SignupOtpPayload): Promise<SignupOtpResponse> {
  return apiRequest<SignupOtpResponse>("/api/auth/signup/request-otp", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function verifySignupOtp(payload: VerifySignupOtpPayload): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/api/auth/signup/verify-otp", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function requestPasswordReset(
  payload: PasswordResetPayload
): Promise<PasswordResetResponse> {
  return apiRequest<PasswordResetResponse>("/api/auth/password-reset/request", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function confirmPasswordReset(
  payload: PasswordResetConfirmPayload
): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/api/auth/password-reset/confirm", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function signupRequest(payload: SignupPayload): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/api/auth/signup", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function loginRequest(payload: LoginPayload): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function logoutRequest(token: string): Promise<void> {
  return apiRequest<void>("/api/auth/logout", { method: "POST" }, token);
}

export function fetchMe(token: string): Promise<UserProfile> {
  return apiRequest<UserProfile>("/api/auth/me", { method: "GET" }, token);
}

export function extractProfileFromText(
  token: string,
  text: string
): Promise<ProfileExtractResult> {
  return apiRequest<ProfileExtractResult>(
    "/api/profile/extract-from-text",
    { method: "POST", body: JSON.stringify({ text }) },
    token
  );
}

export function completeOnboardingRequest(
  token: string,
  payload: OnboardingPayload
): Promise<UserProfile> {
  return apiRequest<UserProfile>(
    "/api/profile/onboarding",
    { method: "POST", body: JSON.stringify(payload) },
    token
  );
}

export function updateProfileRequest(token: string, payload: ProfileUpdatePayload): Promise<UserProfile> {
  return apiRequest<UserProfile>(
    "/api/profile",
    { method: "PATCH", body: JSON.stringify(payload) },
    token
  );
}

/* ------------------------------- Catalog ------------------------------- */

export function searchRestaurants(token: string, filters: RestaurantFilters): Promise<Restaurant[]> {
  return apiRequest<Restaurant[]>(`/api/restaurants${toQuery({ ...filters })}`, {}, token);
}

export function fetchMenu(token: string, restaurantId: string): Promise<Menu> {
  return apiRequest<Menu>(`/api/restaurants/${encodeURIComponent(restaurantId)}/menu`, {}, token);
}

/* --------------------------------- Cart -------------------------------- */

export function fetchCart(token: string): Promise<Cart> {
  return apiRequest<Cart>("/api/cart", {}, token);
}

export function addCartItem(
  token: string,
  dishId: string,
  quantity = 1,
  replaceCart = false
): Promise<Cart> {
  return apiRequest<Cart>(
    "/api/cart/items",
    {
      method: "POST",
      body: JSON.stringify({ dish_id: dishId, quantity, replace_cart: replaceCart }),
    },
    token
  );
}

export function updateCartItem(token: string, dishId: string, quantity: number): Promise<Cart> {
  return apiRequest<Cart>(
    `/api/cart/items/${encodeURIComponent(dishId)}`,
    { method: "PATCH", body: JSON.stringify({ quantity }) },
    token
  );
}

export const updateCartItemRequest = updateCartItem;

export function clearCartRequest(token: string): Promise<Cart> {
  return apiRequest<Cart>("/api/cart", { method: "DELETE" }, token);
}

/* -------------------------------- Orders ------------------------------- */

export function fetchActivePreview(token: string): Promise<OrderPreview | null> {
  return apiRequest<OrderPreview | null>("/api/orders/preview/active", { method: "GET" }, token);
}

export function previewOrderRequest(token: string): Promise<OrderPreview> {
  return apiRequest<OrderPreview>("/api/orders/preview", { method: "POST" }, token);
}

export function placeOrderRequest(
  token: string,
  confirmationId: string,
  confirmHighValue: boolean
): Promise<Order> {
  return apiRequest<Order>(
    "/api/orders",
    {
      method: "POST",
      body: JSON.stringify({ confirmation_id: confirmationId, confirm_high_value: confirmHighValue }),
    },
    token
  );
}

export function listOrders(token: string): Promise<Order[]> {
  return apiRequest<Order[]>("/api/orders", {}, token);
}

export function fetchOrder(token: string, orderId: string): Promise<Order> {
  return apiRequest<Order>(`/api/orders/${encodeURIComponent(orderId)}`, {}, token);
}

export const fetchOrders = listOrders;

export function cancelOrderRequest(token: string, orderId: string): Promise<Order> {
  return apiRequest<Order>(`/api/orders/${encodeURIComponent(orderId)}/cancel`, { method: "POST" }, token);
}

export function streamOrderEvents(
  token: string,
  orderId: string,
  onEvent: (event: string, data: unknown) => void,
  signal?: AbortSignal
): Promise<void> {
  return streamSSE(`/api/orders/${encodeURIComponent(orderId)}/stream`, {
    method: "GET",
    token,
    signal,
    onEvent,
  });
}

/* ----------------------- Genie chat & Preferences ---------------------- */

export function fetchPreferences(token: string): Promise<UserPreferences> {
  return apiRequest<UserPreferences>("/api/preferences", { method: "GET" }, token);
}

export function fetchContextSuggestions(
  token: string,
  city?: string
): Promise<ContextualSuggestions> {
  return apiRequest<ContextualSuggestions>(
    `/api/suggestions/context${toQuery({ city })}`,
    { method: "GET" },
    token
  );
}

export function fetchChatSessions(token: string): Promise<ChatSessionSummary[]> {
  return apiRequest<ChatSessionSummary[]>("/api/chat/sessions", { method: "GET" }, token);
}

export function fetchChatHistory(
  token: string,
  sessionId: string
): Promise<ChatMessageItem[]> {
  return apiRequest<ChatMessageItem[]>(
    `/api/chat/sessions/${encodeURIComponent(sessionId)}`,
    { method: "GET" },
    token
  );
}

export function deleteChatSessionRequest(
  token: string,
  sessionId: string
): Promise<void> {
  return apiRequest<void>(
    `/api/chat/sessions/${encodeURIComponent(sessionId)}`,
    { method: "DELETE" },
    token
  );
}

export function streamChatTurn(
  token: string,
  payload: { message: string; session_id?: string | null },
  onEvent: (event: string, data: unknown) => void,
  signal?: AbortSignal
): Promise<void> {
  return streamSSE("/api/chat/stream", {
    method: "POST",
    token,
    body: payload,
    signal,
    onEvent,
  });
}

export function sendChatMessage(token: string, message: string, sessionId?: string | null): Promise<ChatTurn> {
  return apiRequest<ChatTurn>(
    "/api/chat",
    { method: "POST", body: JSON.stringify({ message, session_id: sessionId ?? undefined }) },
    token
  );
}

/* ------------------------ Group Orders (B3) ------------------------ */

export function createGroupOrderRequest(
  token: string,
  payload: { restaurant_id: string; title: string; safety_mode: GroupSafetyMode }
): Promise<GroupOrder> {
  return apiRequest<GroupOrder>(
    "/api/group-orders",
    { method: "POST", body: JSON.stringify(payload) },
    token
  );
}

export function listGroupOrdersRequest(token: string): Promise<GroupOrder[]> {
  return apiRequest<GroupOrder[]>("/api/group-orders", { method: "GET" }, token);
}

export function fetchGroupOrderRequest(token: string, shareCode: string): Promise<GroupOrder> {
  return apiRequest<GroupOrder>(
    `/api/group-orders/${encodeURIComponent(shareCode)}`,
    { method: "GET" },
    token
  );
}

export function joinGroupOrderRequest(token: string, shareCode: string): Promise<GroupOrder> {
  return apiRequest<GroupOrder>(
    `/api/group-orders/${encodeURIComponent(shareCode)}/join`,
    { method: "POST" },
    token
  );
}

export function addGroupItemRequest(
  token: string,
  shareCode: string,
  dishId: string,
  quantity = 1
): Promise<GroupOrder> {
  return apiRequest<GroupOrder>(
    `/api/group-orders/${encodeURIComponent(shareCode)}/items`,
    { method: "POST", body: JSON.stringify({ dish_id: dishId, quantity }) },
    token
  );
}

export function updateGroupItemRequest(
  token: string,
  shareCode: string,
  itemId: string,
  quantity: number
): Promise<GroupOrder> {
  return apiRequest<GroupOrder>(
    `/api/group-orders/${encodeURIComponent(shareCode)}/items/${encodeURIComponent(itemId)}`,
    { method: "PATCH", body: JSON.stringify({ quantity }) },
    token
  );
}

export function previewGroupOrderRequest(
  token: string,
  shareCode: string
): Promise<GroupOrderPreview> {
  return apiRequest<GroupOrderPreview>(
    `/api/group-orders/${encodeURIComponent(shareCode)}/preview`,
    { method: "POST" },
    token
  );
}

export function placeGroupOrderRequest(
  token: string,
  shareCode: string,
  confirmationId: string,
  confirmHighValue: boolean
): Promise<GroupOrderPlaced> {
  return apiRequest<GroupOrderPlaced>(
    `/api/group-orders/${encodeURIComponent(shareCode)}/place`,
    {
      method: "POST",
      body: JSON.stringify({
        confirmation_id: confirmationId,
        confirm_high_value: confirmHighValue,
      }),
    },
    token
  );
}

export function cancelGroupOrderRequest(token: string, shareCode: string): Promise<GroupOrder> {
  return apiRequest<GroupOrder>(
    `/api/group-orders/${encodeURIComponent(shareCode)}/cancel`,
    { method: "POST" },
    token
  );
}

export function streamGroupOrderEvents(
  token: string,
  shareCode: string,
  onEvent: (event: string, data: unknown) => void,
  signal?: AbortSignal
): Promise<void> {
  return streamSSE(`/api/group-orders/${encodeURIComponent(shareCode)}/stream`, {
    method: "GET",
    token,
    signal,
    onEvent,
  });
}
