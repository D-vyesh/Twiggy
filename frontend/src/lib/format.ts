export { allergenLabel } from "./types";

export function formatINR(amount: number): string {
  return `₹${amount.toLocaleString("en-IN")}`;
}

export function priceBand(band: number): string {
  return "₹".repeat(Math.max(1, Math.min(4, band)));
}

export function timeOfDayGreeting(date = new Date()): string {
  const h = date.getHours();
  if (h < 5) return "Late-night cravings";
  if (h < 12) return "Good morning";
  if (h < 17) return "Good afternoon";
  if (h < 22) return "Good evening";
  return "Late-night cravings";
}

export function firstName(name: string): string {
  return name.replace(/\(.*?\)/g, "").trim().split(/\s+/)[0] || name;
}

export function formatRelativeTime(iso: string): string {
  const then = new Date(iso).getTime();
  const diff = Math.round((Date.now() - then) / 1000);
  if (diff < 45) return "just now";
  if (diff < 3600) return `${Math.round(diff / 60)} min ago`;
  if (diff < 86400) return `${Math.round(diff / 3600)} hr ago`;
  return new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
}

export function formatClock(iso: string | number): string {
  return new Date(iso).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });
}

interface CuisineVisual {
  emoji: string;
  gradient: string;
}

const CUISINE_VISUALS: Record<string, CuisineVisual> = {
  Biryani: { emoji: "🍛", gradient: "from-amber-300 via-orange-400 to-red-500" },
  "North Indian": { emoji: "🍲", gradient: "from-orange-300 via-red-400 to-rose-600" },
  "South Indian": { emoji: "🥞", gradient: "from-yellow-200 via-amber-300 to-orange-500" },
  Chinese: { emoji: "🥡", gradient: "from-red-400 via-rose-500 to-pink-600" },
  "Street Food": { emoji: "🌮", gradient: "from-lime-300 via-amber-300 to-orange-500" },
  Healthy: { emoji: "🥗", gradient: "from-emerald-300 via-teal-400 to-cyan-500" },
  Seafood: { emoji: "🦐", gradient: "from-sky-300 via-cyan-400 to-blue-500" },
  Desserts: { emoji: "🍨", gradient: "from-pink-300 via-fuchsia-400 to-purple-500" },
};

export function cuisineVisual(cuisine: string): CuisineVisual {
  return CUISINE_VISUALS[cuisine] ?? { emoji: "🍽️", gradient: "from-brand-300 via-brand-500 to-chili-500" };
}

export const STATUS_LABELS: Record<string, string> = {
  PLACED: "Order placed",
  ACCEPTED: "Accepted",
  PREPARING: "Preparing",
  OUT_FOR_DELIVERY: "On the way",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
};
