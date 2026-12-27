import { Loader2, Minus, Plus, Trash2 } from "lucide-react";
import { cn } from "../../lib/cn";

interface StepperProps {
  quantity: number;
  onChange: (next: number) => void;
  loading?: boolean;
  size?: "sm" | "md";
  max?: number;
  className?: string;
}

export function QuantityStepper({ quantity, onChange, loading, size = "md", max = 50, className }: StepperProps) {
  const h = size === "sm" ? "h-8" : "h-9";
  const w = size === "sm" ? "w-8" : "w-9";
  return (
    <div
      className={cn(
        "inline-flex items-center overflow-hidden rounded-xl border border-brand-200 bg-white shadow-[0_4px_12px_-6px_rgba(234,88,12,0.4)] dark:border-brand-500/30 dark:bg-night-700",
        h,
        className
      )}
    >
      <button
        type="button"
        onClick={() => onChange(quantity - 1)}
        disabled={loading}
        aria-label={quantity <= 1 ? "Remove item" : "Decrease quantity"}
        className={cn("flex h-full items-center justify-center text-brand-600 transition hover:bg-brand-50 disabled:opacity-50 dark:text-brand-300 dark:hover:bg-brand-500/10", w)}
      >
        {quantity <= 1 ? <Trash2 className="h-3.5 w-3.5" /> : <Minus className="h-3.5 w-3.5" strokeWidth={2.6} />}
      </button>
      <span key={quantity} className="flex min-w-6 animate-pop items-center justify-center text-sm font-bold tabular-nums text-stone-900 dark:text-white">
        {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin text-brand-500" /> : quantity}
      </span>
      <button
        type="button"
        onClick={() => onChange(quantity + 1)}
        disabled={loading || quantity >= max}
        aria-label="Increase quantity"
        className={cn("flex h-full items-center justify-center text-brand-600 transition hover:bg-brand-50 disabled:opacity-50 dark:text-brand-300 dark:hover:bg-brand-500/10", w)}
      >
        <Plus className="h-3.5 w-3.5" strokeWidth={2.6} />
      </button>
    </div>
  );
}
