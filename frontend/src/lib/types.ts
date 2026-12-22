export type DietType = "veg" | "jain" | "eggetarian" | "nonveg";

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
  diet: DietType;
  allergens: string[];
  default_budget: number;
}
