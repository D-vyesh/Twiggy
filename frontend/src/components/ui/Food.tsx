import { Flame, Star } from "lucide-react";
import { cn } from "../../lib/cn";

export function Logo({ size = "md", showText = true, className }: { size?: "sm" | "md" | "lg"; showText?: boolean; className?: string }) {
  const box = size === "sm" ? "h-8 w-8 rounded-[10px]" : size === "lg" ? "h-12 w-12 rounded-2xl" : "h-10 w-10 rounded-xl";
  return (
    <div className={cn("flex items-center gap-2.5", className)}>
      <div className={cn("relative flex shrink-0 items-center justify-center bg-brand-gradient shadow-[0_8px_20px_-8px_rgba(234,88,12,0.7)]", box)}>
        <svg viewBox="0 0 64 64" className="h-[70%] w-[70%]" aria-hidden="true">
          <g fill="none" stroke="#fff" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round">
            <path d="M20 12v14a7 7 0 0 0 7 7v19" />
            <path d="M20 12v11M27 12v11M34 12v14a7 7 0 0 1-7 7" />
          </g>
          <path d="M47 10l2.6 6.2 6.2 2.6-6.2 2.6L47 27.6l-2.6-6.2-6.2-2.6 6.2-2.6z" fill="#fff" />
          <path d="M45 36l1.6 3.6 3.6 1.6-3.6 1.6L45 46.4l-1.6-3.6-3.6-1.6 3.6-1.6z" fill="#fff" opacity=".85" />
        </svg>
      </div>
      {showText && (
        <div className="leading-none">
          <div className={cn("font-display font-extrabold tracking-tight text-stone-900 dark:text-white", size === "lg" ? "text-xl" : "text-[17px]")}>
            Twiggy <span className="text-brand-gradient">Genie</span>
          </div>
          {size !== "sm" && (
            <div className="mt-1 text-[10px] font-semibold uppercase tracking-[0.16em] text-stone-400">
              AI ordering · MCP
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/** Indian-style food classification marker: green square (veg), red triangle (non-veg), amber (egg). */
export function VegMark({ type, className }: { type: string; className?: string }) {
  const isVeg = type === "veg";
  const isEgg = type === "egg";
  const color = isVeg ? "border-emerald-600 text-emerald-600" : isEgg ? "border-amber-500 text-amber-500" : "border-red-600 text-red-600";
  const label = isVeg ? "Vegetarian" : isEgg ? "Contains egg" : "Non-vegetarian";
  return (
    <span
      title={label}
      aria-label={label}
      className={cn("inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-[4px] border-[1.5px] bg-white dark:bg-transparent", color, className)}
    >
      {isVeg || isEgg ? (
        <span className="h-2 w-2 rounded-full bg-current" />
      ) : (
        <span className="h-0 w-0 border-x-[4px] border-b-[7px] border-x-transparent border-b-current" />
      )}
    </span>
  );
}

export function SpiceMeter({ level, max = 5, className }: { level: number; max?: number; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-[1px]", className)} title={`Spice ${level}/${max}`} aria-label={`Spice level ${level} of ${max}`}>
      {Array.from({ length: max }).map((_, i) => (
        <Flame
          key={i}
          className={cn(
            "h-3 w-3",
            i < level ? "fill-current text-chili-500" : "text-stone-300 dark:text-stone-600"
          )}
          strokeWidth={2.2}
        />
      ))}
    </span>
  );
}

export function Rating({ value, className }: { value: number; className?: string }) {
  const tone =
    value >= 4
      ? "bg-emerald-600 text-white"
      : value >= 3.5
        ? "bg-amber-500 text-white"
        : "bg-stone-500 text-white";
  return (
    <span className={cn("inline-flex items-center gap-0.5 rounded-md px-1.5 py-0.5 text-[11px] font-bold tabular-nums", tone, className)}>
      {value.toFixed(1)}
      <Star className="h-2.5 w-2.5 fill-current" strokeWidth={0} />
    </span>
  );
}

export function Avatar({ name, size = "md", className }: { name: string; size?: "sm" | "md" | "lg"; className?: string }) {
  const initials = name
    .replace(/\(.*?\)/g, "")
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("") || "T";
  const dims = size === "sm" ? "h-7 w-7 text-[11px]" : size === "lg" ? "h-16 w-16 text-xl" : "h-9 w-9 text-sm";
  return (
    <span className={cn("inline-flex shrink-0 items-center justify-center rounded-full bg-brand-gradient font-display font-bold text-white ring-2 ring-white dark:ring-night-800", dims, className)}>
      {initials}
    </span>
  );
}
