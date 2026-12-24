import { Monitor, Moon, Sun } from "lucide-react";
import { useTheme } from "../../context/ThemeContext";
import { cn } from "../../lib/cn";

export function ThemeToggle({ className }: { className?: string }) {
  const { mode, cycle } = useTheme();
  const label = mode === "light" ? "Light theme" : mode === "dark" ? "Dark theme" : "System theme";
  return (
    <button
      type="button"
      onClick={cycle}
      title={`${label} (click to switch)`}
      aria-label={`${label}. Click to switch theme`}
      className={cn(
        "relative flex h-9 w-9 items-center justify-center rounded-xl border border-stone-200/80 bg-white/70 text-stone-600 transition hover:border-brand-300 hover:text-brand-600 dark:border-white/10 dark:bg-white/[0.04] dark:text-stone-300 dark:hover:text-brand-300",
        className
      )}
    >
      <span key={mode} className="animate-scale-in">
        {mode === "light" ? <Sun className="h-4 w-4" /> : mode === "dark" ? <Moon className="h-4 w-4" /> : <Monitor className="h-4 w-4" />}
      </span>
    </button>
  );
}
