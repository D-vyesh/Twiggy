import { useState } from "react";
import { AlertCircle, Check, ChevronDown, Copy, Loader2, Wrench } from "lucide-react";
import { cn } from "../lib/cn";
import type { ToolCallTrace } from "../lib/types";

const FRIENDLY_TOOL_LABELS: Record<string, string> = {
  search_restaurants: "Search restaurants",
  get_menu: "Inspect menu",
  add_to_cart: "Update cart",
  view_cart: "View cart",
  preview_order: "Generate order preview",
  place_order: "Place confirmed order",
  track_order: "Track order status",
  cancel_order: "Cancel order",
};

export function ToolCallCard({ trace }: { trace: ToolCallTrace }) {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);

  const friendlyLabel = FRIENDLY_TOOL_LABELS[trace.tool_name] ?? trace.tool_name;

  const handleCopyJson = async () => {
    try {
      await navigator.clipboard.writeText(
        JSON.stringify(
          {
            tool_name: trace.tool_name,
            arguments: trace.arguments,
            is_error: trace.is_error,
            error_code: trace.error_code ?? null,
            duration_ms: trace.duration_ms,
            result: trace.result ?? null,
          },
          null,
          2,
        ),
      );
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard blocked in insecure context */
    }
  };

  return (
    <div
      className={cn(
        "overflow-hidden rounded-2xl border text-xs transition",
        trace.running
          ? "border-brand-300/80 bg-brand-50/70 dark:border-brand-500/40 dark:bg-brand-500/10"
          : trace.is_error
            ? "border-red-200/90 bg-red-50/60 dark:border-red-500/30 dark:bg-red-500/10"
            : "border-stone-200/80 bg-white/90 dark:border-white/10 dark:bg-white/[0.04]"
      )}
    >
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-full items-center justify-between gap-2.5 px-3 py-2 text-left transition hover:bg-stone-50/80 dark:hover:bg-white/[0.04]"
      >
        <div className="flex min-w-0 items-center gap-2">
          <span
            className={cn(
              "flex h-5 w-5 shrink-0 items-center justify-center rounded-md",
              trace.running
                ? "bg-brand-100 text-brand-600 dark:bg-brand-500/25 dark:text-brand-300"
                : trace.is_error
                  ? "bg-red-100 text-red-600 dark:bg-red-500/20 dark:text-red-300"
                  : "bg-emerald-100 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300"
            )}
          >
            {trace.running ? (
              <Loader2 className="h-3 w-3 animate-spin" />
            ) : trace.is_error ? (
              <AlertCircle className="h-3 w-3" />
            ) : (
              <Check className="h-3 w-3" strokeWidth={3} />
            )}
          </span>
          <Wrench className="h-3 w-3 shrink-0 text-stone-400" />
          <span className="shrink-0 font-semibold text-stone-900 dark:text-white">
            {friendlyLabel}
          </span>
          <code className="hidden rounded-md bg-stone-100 px-1.5 py-0.5 font-mono text-[10.5px] font-medium text-stone-600 md:inline dark:bg-white/[0.08] dark:text-stone-300">
            {trace.tool_name}
          </code>
          {trace.summary && (
            <span className="hidden truncate text-stone-500 sm:inline dark:text-stone-400">
              — {trace.summary}
            </span>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {trace.error_code && (
            <span className="rounded-md bg-red-100 px-1.5 py-0.5 font-mono text-[10px] font-bold text-red-700 dark:bg-red-500/20 dark:text-red-300">
              {trace.error_code}
            </span>
          )}
          <span className="font-mono text-[10.5px] text-stone-400 tabular-nums">
            {trace.running ? "running…" : `${trace.duration_ms}ms`}
          </span>
          <ChevronDown
            className={cn("h-3.5 w-3.5 text-stone-400 transition-transform", open && "rotate-180")}
          />
        </div>
      </button>

      {open && (
        <div className="space-y-2 border-t border-stone-200/70 bg-stone-50/80 px-3 py-2.5 font-mono text-[11px] dark:border-white/10 dark:bg-black/25">
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <code className="text-[10.5px] font-bold text-brand-700 dark:text-brand-300">
                /mcp · {trace.tool_name}
              </code>
              {trace.summary && (
                <p className="mt-0.5 font-sans text-xs font-medium text-stone-700 dark:text-stone-300">
                  {trace.summary}
                </p>
              )}
            </div>
            <button
              type="button"
              onClick={() => void handleCopyJson()}
              className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-stone-200 bg-white px-2 py-1 font-sans text-[10.5px] font-semibold text-stone-600 transition hover:border-brand-300 hover:text-stone-900 dark:border-white/10 dark:bg-white/5 dark:text-stone-300 dark:hover:text-white"
            >
              {copied ? <Check className="h-3 w-3 text-emerald-500" /> : <Copy className="h-3 w-3" />}
              {copied ? "Copied" : "Copy JSON"}
            </button>
          </div>
          <div>
            <div className="mb-1 text-[10px] font-bold uppercase tracking-wider text-stone-400">Arguments</div>
            <pre className="overflow-x-auto rounded-xl bg-white p-2 text-stone-700 ring-1 ring-stone-200/70 dark:bg-night-800 dark:text-stone-200 dark:ring-white/10">
              {JSON.stringify(trace.arguments, null, 2)}
            </pre>
          </div>
          {trace.result && (
            <div>
              <div className="mb-1 text-[10px] font-bold uppercase tracking-wider text-stone-400">Result</div>
              <pre className="max-h-48 overflow-auto rounded-xl bg-white p-2 text-stone-700 ring-1 ring-stone-200/70 dark:bg-night-800 dark:text-stone-200 dark:ring-white/10">
                {JSON.stringify(trace.result, null, 2)}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
