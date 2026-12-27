import { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Loader2,
  Terminal,
} from "lucide-react";
import type { ToolCallTrace } from "../lib/types";

interface ToolTraceListProps {
  traces: ToolCallTrace[];
}

export function ToolTraceList({ traces }: ToolTraceListProps) {
  const hasRunning = traces.some((t) => t.running);
  const hasError = traces.some((t) => t.is_error);
  const [expanded, setExpanded] = useState<boolean>(true);
  const [openCallIds, setOpenCallIds] = useState<Record<string, boolean>>({});

  if (traces.length === 0) {
    return null;
  }

  const totalDuration = traces.reduce((acc, t) => acc + (t.duration_ms || 0), 0);

  const toggleCallDetail = (callId: string) => {
    setOpenCallIds((prev) => ({ ...prev, [callId]: !prev[callId] }));
  };

  return (
    <div className="mb-2.5 overflow-hidden rounded-xl border border-stone-200 bg-white/95 text-xs shadow-2xs">
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="flex w-full items-center justify-between gap-2 bg-stone-50/90 px-3 py-2 text-left transition hover:bg-stone-100/80"
      >
        <div className="flex items-center gap-2">
          {hasRunning ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin text-orange-600" />
          ) : hasError ? (
            <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
          ) : (
            <Terminal className="h-3.5 w-3.5 text-emerald-600" />
          )}
          <span className="font-semibold text-stone-800">
            MCP Tool Trace ({traces.length} {traces.length === 1 ? "call" : "calls"})
          </span>
          <span className="rounded bg-stone-200/70 px-1.5 py-0.5 font-mono text-[10px] text-stone-600">
            /mcp
          </span>
        </div>
        <div className="flex items-center gap-2 text-[11px] text-stone-500">
          {!hasRunning && totalDuration > 0 && <span>{totalDuration}ms</span>}
          {expanded ? (
            <ChevronDown className="h-3.5 w-3.5" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5" />
          )}
        </div>
      </button>

      {expanded && (
        <div className="divide-y divide-stone-100">
          {traces.map((trace) => {
            const detailOpen = Boolean(openCallIds[trace.call_id]);
            return (
              <div key={trace.call_id} className="px-3 py-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    {trace.running ? (
                      <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-orange-600" />
                    ) : trace.is_error ? (
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-600" />
                    ) : (
                      <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-600" />
                    )}
                    <code className="rounded bg-stone-100 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-stone-900">
                      {trace.tool_name}
                    </code>
                    {trace.is_error && trace.error_code && (
                      <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-900">
                        {trace.error_code}
                      </span>
                    )}
                  </div>

                  <div className="flex items-center gap-2">
                    {!trace.running && trace.duration_ms > 0 && (
                      <span className="text-[11px] text-stone-400">{trace.duration_ms}ms</span>
                    )}
                    <button
                      type="button"
                      onClick={() => toggleCallDetail(trace.call_id)}
                      className="rounded px-1.5 py-0.5 text-[11px] font-medium text-orange-700 hover:bg-orange-50"
                    >
                      {detailOpen ? "Hide JSON" : "Inspect"}
                    </button>
                  </div>
                </div>

                {trace.summary && (
                  <p className="mt-1 text-[11px] text-stone-600">{trace.summary}</p>
                )}

                {detailOpen && (
                  <div className="mt-2 space-y-1.5 rounded-lg bg-stone-900 p-2.5 font-mono text-[11px] text-stone-100">
                    <div>
                      <span className="text-orange-300">arguments:</span>{" "}
                      <pre className="mt-0.5 max-h-36 overflow-auto whitespace-pre-wrap text-stone-200">
                        {JSON.stringify(trace.arguments, null, 2)}
                      </pre>
                    </div>
                    {trace.result && (
                      <div className="border-t border-stone-700 pt-1.5">
                        <span className="text-emerald-300">structuredContent:</span>
                        <pre className="mt-0.5 max-h-48 overflow-auto whitespace-pre-wrap text-stone-200">
                          {JSON.stringify(trace.result, null, 2)}
                        </pre>
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
