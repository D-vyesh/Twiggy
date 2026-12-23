export type DietType = "veg" | "jain" | "eggetarian" | "nonveg";

export const CITIES = [
  "Bengaluru",
  "Mumbai",
  "Delhi",
  "Hyderabad",
  "Pune",
  "Chennai",
] as const;

export const DIET_OPTIONS: { value: DietType; label: string; description: string }[] = [
  { value: "veg", label: "Vegetarian", description: "Strict veg only" },
  { value: "jain", label: "Jain", description: "Jain-friendly veg only" },
  { value: "eggetarian", label: "Eggetarian", description: "Veg + egg dishes" },
  { value: "nonveg", label: "Non-Veg", description: "All dishes allowed" },
];

export const ALLERGEN_OPTIONS = [
  { value: "peanut", label: "Peanuts" },
  { value: "tree_nut", label: "Tree Nuts" },
  { value: "dairy", label: "Dairy" },
  { value: "gluten", label: "Gluten" },
  { value: "soy", label: "Soy" },
  { value: "egg", label: "Egg" },
  { value: "shellfish", label: "Shellfish" },
] as const;

export interface HealthStatus {
  status: string;
  service: string;
  app_env: string;
  llm_provider: string;
  llm_model: string;
  restaurants_count: number;
  open_restaurants_count: number;
  closed_restaurants_count: number;
  dishes_count: number;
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

export interface LoginPayload {
  email: string;
  password: string;
}

export interface ProfileUpdatePayload {
  name?: string;
  city?: string;
  address?: string;
  diet?: DietType;
  allergens?: string[];
  default_budget?: number;
}
