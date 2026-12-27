export type DietType = "veg" | "jain" | "eggetarian" | "nonveg";
export type SpicePreference = "mild" | "medium" | "spicy" | "extra_spicy";

export const CITIES = [
  "Bengaluru",
  "Mumbai",
  "Delhi",
  "Hyderabad",
  "Pune",
  "Chennai",
] as const;

export const CUISINES = [
  "Biryani",
  "North Indian",
  "South Indian",
  "Chinese",
  "Street Food",
  "Healthy",
  "Seafood",
  "Desserts",
] as const;

export const DIET_OPTIONS: { value: DietType; label: string; description: string }[] = [
  { value: "veg", label: "Vegetarian", description: "Strict veg only" },
  { value: "jain", label: "Jain", description: "Jain-friendly veg only" },
  { value: "eggetarian", label: "Eggetarian", description: "Veg + egg dishes" },
  { value: "nonveg", label: "Non-Veg", description: "All dishes allowed" },
];

export const DIET_LABELS: Record<DietType, string> = {
  veg: "Veg",
  jain: "Jain",
  eggetarian: "Egg",
  nonveg: "Non-Veg",
};

export const ALLERGEN_OPTIONS = [
  { value: "peanut", label: "Peanuts" },
  { value: "tree_nut", label: "Tree Nuts" },
  { value: "dairy", label: "Dairy" },
  { value: "gluten", label: "Gluten" },
  { value: "soy", label: "Soy" },
  { value: "egg", label: "Egg" },
  { value: "shellfish", label: "Shellfish" },
] as const;

export const HEALTH_CONDITION_OPTIONS: {
  value: string;
  label: string;
  hint: string;
  autoAllergen?: string;
}[] = [
  { value: "diabetes", label: "Diabetes / Low Sugar", hint: "Avoids desserts & sugary picks" },
  { value: "hypertension", label: "High BP / Low Sodium", hint: "Lighter, less salty meals" },
  { value: "lactose_intolerant", label: "Lactose Intolerant", hint: "Auto-blocks Dairy in code", autoAllergen: "dairy" },
  { value: "celiac", label: "Celiac / Gluten-Free", hint: "Auto-blocks Gluten in code", autoAllergen: "gluten" },
  { value: "gerd_acidity", label: "Acidity / GERD", hint: "Favors mild, low-spice dishes" },
  { value: "pcos", label: "PCOS / Low GI", hint: "Balanced, low-sugar options" },
  { value: "cholesterol", label: "Heart-Healthy / Low Oil", hint: "Steamed & lighter picks" },
  { value: "high_protein", label: "Fitness / High Protein", hint: "Protein-forward meals" },
  { value: "weight_loss", label: "Calorie-Conscious", hint: "Light & healthy bowls" },
];

export const SPICE_PREFERENCE_OPTIONS: {
  value: SpicePreference;
  label: string;
  level: number;
  description: string;
}[] = [
  { value: "mild", label: "Mild", level: 1, description: "Gentle, low chili" },
  { value: "medium", label: "Medium", level: 2, description: "Balanced Indian spice" },
  { value: "spicy", label: "Spicy", level: 4, description: "Bold & fiery kick" },
  { value: "extra_spicy", label: "Extra Spicy", level: 5, description: "Maximum heat" },
];

export function allergenLabel(value: string): string {
  return ALLERGEN_OPTIONS.find((a) => a.value === value)?.label ?? value.replace(/_/g, " ");
}

export function healthConditionLabel(value: string): string {
  return (
    HEALTH_CONDITION_OPTIONS.find((h) => h.value === value)?.label ??
    value.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())
  );
}

export function spiceLabel(value: SpicePreference | null | undefined): string {
  if (!value) return "No preference";
  return SPICE_PREFERENCE_OPTIONS.find((s) => s.value === value)?.label ?? value;
}

export interface HealthStatus {
  status: string;
  service: string;
  app_env: string;
  llm_provider: string;
  llm_model: string;
  llm_configured?: boolean;
  resend_configured?: boolean;
  email_delivery_mode?: "resend" | "console_dev" | "unconfigured" | string;
  restaurants_count: number;
  open_restaurants_count: number;
  closed_restaurants_count: number;
  dishes_count: number;
  mcp_endpoint?: string;
  mcp_tools_count?: number;
}

export interface AuthProviders {
  google_enabled: boolean;
  email_otp_enabled: boolean;
  resend_configured: boolean;
  direct_signup_allowed: boolean;
  otp_ttl_minutes: number;
  otp_resend_cooldown_sec: number;
}

export interface UserProfile {
  id: string;
  email: string;
  name: string;
  city: string;
  address: string;
  lat: number;
  lng: number;
  diet: DietType;
  allergens: string[];
  default_budget: number;
  email_verified: boolean;
  auth_provider: string;
  avatar_url: string | null;
  onboarding_completed: boolean;
  onboarding_mode: "ai" | "manual" | null;
  health_conditions: string[];
  custom_allergens: string[];
  spice_preference: SpicePreference | null;
  favorite_cuisines: string[];
  disliked_ingredients: string[];
  preferred_max_eta_minutes: number | null;
  dietary_notes: string;
}

export interface AuthResponse {
  token: string;
  user: UserProfile;
}

export interface SignupPayload {
  email: string;
  password: string;
  name: string;
  city: string;
  address: string;
  diet: DietType;
  allergens: string[];
  default_budget: number;
}

export interface SignupOtpPayload {
  email: string;
  password: string;
  name?: string;
}

export interface SignupOtpResponse {
  status: "otp_sent";
  email: string;
  expires_in_seconds: number;
  resend_cooldown_seconds: number;
  delivery_mode: string;
  message: string;
}

export interface VerifySignupOtpPayload {
  email: string;
  otp_code: string;
}

export interface PasswordResetPayload {
  email: string;
}

export interface PasswordResetResponse {
  status: "otp_sent";
  email: string;
  expires_in_seconds: number;
  resend_cooldown_seconds: number;
  message: string;
}

export interface PasswordResetConfirmPayload {
  email: string;
  otp_code: string;
  new_password: string;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface ProfileExtractResult {
  city: string | null;
  unsupported_city_mentioned: string | null;
  diet: DietType | null;
  allergens: string[];
  custom_allergens: string[];
  health_conditions: string[];
  favorite_cuisines: string[];
  spice_preference: SpicePreference | null;
  disliked_ingredients: string[];
  default_budget: number | null;
  preferred_max_eta_minutes: number | null;
  address: string | null;
  dietary_notes: string;
  missing_required: string[];
  inferred_notes: string[];
  extraction_source: "gemini" | "fallback";
}

export interface OnboardingPayload {
  name?: string;
  city: string;
  diet: DietType;
  allergens: string[];
  custom_allergens: string[];
  health_conditions: string[];
  favorite_cuisines: string[];
  spice_preference: SpicePreference | null;
  disliked_ingredients: string[];
  default_budget: number;
  preferred_max_eta_minutes: number | null;
  address?: string;
  dietary_notes: string;
  onboarding_mode: "ai" | "manual";
}

export interface ProfileUpdatePayload {
  name?: string;
  city?: string;
  address?: string;
  diet?: DietType;
  allergens?: string[];
  custom_allergens?: string[];
  health_conditions?: string[];
  favorite_cuisines?: string[];
  spice_preference?: SpicePreference | null;
  clear_spice_preference?: boolean;
  disliked_ingredients?: string[];
  default_budget?: number;
  preferred_max_eta_minutes?: number | null;
  clear_preferred_max_eta?: boolean;
  dietary_notes?: string;
}

/* ---------------------------- Commerce (M2) ---------------------------- */

export interface Dish {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  rating: number;
  image_url?: string;
  eta_minutes: number;
  diet_compatible: boolean;
  allergen_conflicts: string[];
  safe_for_user: boolean;
}

export interface Restaurant {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  lat: number;
  lng: number;
  rating: number;
  open_hours: string;
  is_open: boolean;
  price_band: number;
  image_url?: string;
  distance_km: number;
  travel_minutes: number;
  estimated_eta_minutes: number;
  min_dish_price: number | null;
  matching_dishes: Dish[];
}

export interface Menu {
  restaurant: Restaurant;
  dishes: Dish[];
}

export interface RestaurantFilters {
  city?: string;
  query?: string;
  cuisine?: string;
  veg_only?: boolean;
  jain_only?: boolean;
  max_price?: number;
  min_rating?: number;
  max_eta_minutes?: number;
  min_spice_level?: number;
  include_closed?: boolean;
  safe_only?: boolean;
  limit?: number;
}

export interface CartItem {
  dish_id: string;
  dish_name: string;
  restaurant_id: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  unit_price: number;
  quantity: number;
  line_total: number;
  prep_minutes: number;
  image_url?: string;
}

export interface Cart {
  restaurant_id: string | null;
  restaurant_name: string | null;
  restaurant_is_open: boolean | null;
  items: CartItem[];
  item_count: number;
  subtotal: number;
  estimated_eta_minutes: number | null;
  default_budget: number;
  exceeds_budget: boolean;
  requires_high_value_confirm: boolean;
}

export interface OrderPreview {
  confirmation_id: string;
  expires_at: string;
  restaurant_id: string;
  restaurant_name: string;
  delivery_address: string;
  items: CartItem[];
  total_amount: number;
  eta_minutes: number;
  exceeds_budget: boolean;
  budget_warning: string | null;
  requires_high_value_confirm: boolean;
  high_value_warning: string | null;
}

export type OrderStatus =
  | "PLACED"
  | "ACCEPTED"
  | "PREPARING"
  | "OUT_FOR_DELIVERY"
  | "DELIVERED"
  | "CANCELLED";

export type OrderStage = OrderStatus;

export const ORDER_STAGES: OrderStatus[] = [
  "PLACED",
  "ACCEPTED",
  "PREPARING",
  "OUT_FOR_DELIVERY",
  "DELIVERED",
];

export const CANCELLABLE_STAGES: OrderStatus[] = ["PLACED", "ACCEPTED", "PREPARING"];

export interface OrderItem {
  dish_id: string;
  dish_name: string;
  unit_price: number;
  quantity: number;
  line_total: number;
  image_url?: string;
}

export interface Order {
  id: string;
  restaurant_id: string;
  restaurant_name: string;
  delivery_address: string;
  total_amount: number;
  eta_minutes: number;
  status: OrderStatus;
  progress_percent: number;
  placed_at: string;
  cancelled_at: string | null;
  items: OrderItem[];
}

/* ------------------------------ Genie chat ----------------------------- */

export interface ToolCallTrace {
  call_id: string;
  step: number;
  tool_name: string;
  arguments: Record<string, unknown>;
  is_error: boolean;
  error_code?: string | null;
  duration_ms: number;
  summary: string;
  result?: Record<string, unknown> | null;
  running?: boolean;
}

export interface TokenUsage {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
}

export interface ChatTurn {
  session_id: string;
  user_message_id: string;
  assistant_message_id: string;
  reply: string;
  tool_calls: ToolCallTrace[];
  cart: Cart;
  active_preview: OrderPreview | null;
  latest_order: Order | null;
  usage?: TokenUsage;
  latency_ms: number;
}

export type ChatTurnResult = ChatTurn;

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  tool_calls?: ToolCallTrace[];
  created_at: number;
  tone?: "default" | "notice" | "error";
}

export interface ChatMessageItem {
  id: string;
  session_id: string;
  role: "user" | "assistant";
  content: string;
  tool_calls: ToolCallTrace[];
  created_at: string;
  streaming?: boolean;
  preview?: OrderPreview | null;
  order?: Order | null;
  latency_ms?: number;
  tone?: "default" | "notice" | "error";
}

export interface ChatSessionSummary {
  session_id: string;
  title: string;
  message_count: number;
  updated_at: string;
}

export interface FavoriteRestaurant {
  restaurant_id: string;
  restaurant_name: string;
  cuisine: string;
  city: string;
  is_open: boolean;
  order_count: number;
}

export interface UsualDish {
  dish_id: string;
  dish_name: string;
  restaurant_id: string;
  restaurant_name: string;
  restaurant_city: string;
  restaurant_is_open: boolean;
  unit_price: number;
  order_count: number;
  total_quantity: number;
  safe_for_user: boolean;
  safety_note: string | null;
  image_url?: string;
}

export interface UserPreferences {
  total_past_orders: number;
  favorite_restaurants: FavoriteRestaurant[];
  usual_dishes: UsualDish[];
  last_order_summary: string | null;
}

/* ------------------ Contextual Suggestions (B4) ------------------ */

export type MealSlot = "breakfast" | "lunch" | "evening_snack" | "dinner" | "late_night";
export type WeatherCategory = "rainy" | "hot" | "cool" | "pleasant";

export interface WeatherSnapshot {
  city: string;
  temperature_c: number;
  humidity_percent: number | null;
  weather_code: number;
  condition: string;
  weather_category: WeatherCategory;
  icon: "sun" | "rain" | "cloud" | "partly_cloudy" | "moon";
  source: "open-meteo" | "fallback";
}

export interface SuggestedDish {
  dish_id: string;
  dish_name: string;
  restaurant_id: string;
  restaurant_name: string;
  cuisine: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  price: number;
  eta_minutes: number;
  rating: number;
  reason_tag: string;
  image_url?: string;
}

export interface ContextualSuggestions {
  city: string;
  meal_slot: MealSlot;
  meal_slot_label: string;
  local_time_label: string;
  weather: WeatherSnapshot;
  headline: string;
  reason: string;
  suggested_cuisines: string[];
  suggested_dishes: SuggestedDish[];
  suggested_prompts: string[];
}

/* ------------------------ Group Orders (B3) ------------------------ */

export type GroupSafetyMode = "shared_strict" | "individual";
export type GroupStatus = "OPEN" | "PLACED" | "CANCELLED";

export interface GroupMember {
  user_id: string;
  name: string;
  diet: DietType;
  allergens: string[];
  role: "host" | "member";
  joined_at: string;
  item_count: number;
  subtotal: number;
}

export interface GroupItem {
  id: string;
  dish_id: string;
  dish_name: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  unit_price: number;
  quantity: number;
  line_total: number;
  added_by_user_id: string;
  added_by_name: string;
  is_safe: boolean;
  conflict_reason: string | null;
  image_url?: string;
}

export interface GroupOrder {
  id: string;
  share_code: string;
  title: string;
  status: GroupStatus;
  safety_mode: GroupSafetyMode;
  host_user_id: string;
  host_name: string;
  restaurant_id: string;
  restaurant_name: string;
  restaurant_city: string;
  restaurant_cuisine: string;
  restaurant_is_open: boolean;
  restaurant_image_url?: string;
  delivery_address: string;
  merged_diet: DietType;
  merged_allergens: string[];
  members: GroupMember[];
  items: GroupItem[];
  item_count: number;
  subtotal: number;
  estimated_eta_minutes: number;
  requires_high_value_confirm: boolean;
  has_conflicts: boolean;
  conflict_count: number;
  is_member: boolean;
  is_host: boolean;
  placed_order_id: string | null;
  placed_order: Order | null;
  created_at: string;
  updated_at: string;
}

export interface GroupOrderPreview {
  confirmation_id: string;
  expires_at: string;
  share_code: string;
  restaurant_id: string;
  restaurant_name: string;
  delivery_address: string;
  merged_diet: DietType;
  merged_allergens: string[];
  member_count: number;
  items: GroupItem[];
  total_amount: number;
  eta_minutes: number;
  requires_high_value_confirm: boolean;
  high_value_warning: string | null;
}

export interface GroupOrderPlaced {
  group_order: GroupOrder;
  order: Order;
}
