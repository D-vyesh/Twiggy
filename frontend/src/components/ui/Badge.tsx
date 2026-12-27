import type { HTMLAttributes } from "react";
import { cn } from "../../lib/cn";

type Tone = "brand" | "success" | "warning" | "danger" | "neutral" | "info";

const TONES: Record<Tone, string> = {
  brand:
    "bg-brand-50 text-brand-700 ring-brand-200/80 dark:bg-brand-500/10 dark:text-brand-300 dark:ring-brand-500/25",
  success:
    "bg-emerald-50 text-emerald-700 ring-emerald-200/80 dark:bg-emerald-500/10 dark:text-emerald-300 dark:ring-emerald-500/25",
  warning:
    "bg-amber-50 text-amber-800 ring-amber-200/80 dark:bg-amber-500/10 dark:text-amber-300 dark:ring-amber-500/25",
  danger:
    "bg-red-50 text-red-700 ring-red-200/80 dark:bg-red-500/10 dark:text-red-300 dark:ring-red-500/25",
  neutral:
    "bg-stone-100 text-stone-700 ring-stone-200/80 dark:bg-white/[0.06] dark:text-stone-300 dark:ring-white/10",
  info: "bg-sky-50 text-sky-700 ring-sky-200/80 dark:bg-sky-500/10 dark:text-sky-300 dark:ring-sky-500/25",
};

interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  tone?: Tone;
  size?: "sm" | "md";
}

export function Badge({ tone = "neutral", size = "sm", className, ...rest }: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 whitespace-nowrap rounded-full font-semibold ring-1 ring-inset",
        size === "sm" ? "px-2 py-0.5 text-[11px]" : "px-2.5 py-1 text-xs",
        TONES[tone],
        className
      )}
      {...rest}
    />
  );
}
