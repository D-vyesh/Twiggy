import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  MapPin,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import type { OrderPreview } from "../lib/types";

interface OrderPreviewCardProps {
  preview: OrderPreview;
  isActive: boolean;
  disabled?: boolean;
  onQuickConfirm?: () => void;
  onQuickEdit?: (prompt: string) => void;
}

export function OrderPreviewCard({
  preview,
  isActive,
  disabled = false,
  onQuickConfirm,
  onQuickEdit,
}: OrderPreviewCardProps) {
  return (
    <div className="mt-3 overflow-hidden rounded-2xl border border-orange-200 bg-white text-xs shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-orange-100 bg-orange-50/70 px-4 py-2.5">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wide text-orange-700">
            Order Preview · Confirmation Required
          </div>
          <div className="text-sm font-bold text-stone-900">{preview.restaurant_name}</div>
        </div>
        <span className="inline-flex items-center gap-1 rounded-full border border-orange-200 bg-white px-2.5 py-1 font-semibold text-orange-900">
          <Clock className="h-3.5 w-3.5 text-orange-600" />
          ETA {preview.eta_minutes} min
        </span>
      </div>

      <div className="space-y-2.5 p-4">
        <div className="divide-y divide-stone-100">
          {preview.items.map((item) => (
            <div key={item.dish_id} className="flex items-center justify-between gap-2 py-1.5">
              <div className="flex items-center gap-2">
                <span
                  className={`inline-block h-2.5 w-2.5 shrink-0 rounded-full ${
                    item.veg_type === "veg"
                      ? "bg-emerald-600"
                      : item.veg_type === "egg"
                        ? "bg-amber-500"
                        : "bg-red-600"
                  }`}
                  title={item.veg_type}
                />
                <span className="font-medium text-stone-900">
                  {item.quantity} × {item.dish_name}
                </span>
                {item.jain_friendly && (
                  <span className="rounded bg-emerald-50 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-700">
                    Jain
                  </span>
                )}
              </div>
              <span className="font-semibold text-stone-800">₹{item.line_total}</span>
            </div>
          ))}
        </div>

        <div className="flex items-center justify-between border-t border-stone-200 pt-2.5 text-sm font-bold text-stone-950">
          <span>Total Payable</span>
          <span>₹{preview.total_amount}</span>
        </div>

        <div className="flex items-start justify-between gap-2 rounded-xl bg-stone-50 px-3 py-2 text-[11px] text-stone-600">
          <div className="flex items-start gap-1.5">
            <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-orange-600" />
            <span>
              Delivering to <strong className="text-stone-800">{preview.delivery_address}</strong>
            </span>
          </div>
          <span className="inline-flex shrink-0 items-center gap-1 rounded bg-emerald-50 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-800">
            <ShieldCheck className="h-3 w-3" />
            Profile-locked
          </span>
        </div>

        {preview.exceeds_budget && preview.budget_warning && (
          <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] font-medium text-amber-900">
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
            <span>{preview.budget_warning}</span>
          </div>
        )}

        {preview.requires_high_value_confirm && (
          <div className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-[11px] font-medium text-red-900">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
            <div>
              <div className="font-bold">High-Value Order Guardrail (&gt; ₹2,000)</div>
              <div>
                {preview.high_value_warning ??
                  "Orders strictly above ₹2,000 require two separate confirmations before placement."}
              </div>
            </div>
          </div>
        )}

        {isActive && (
          <div className="flex flex-wrap items-center gap-2 pt-1">
            {onQuickConfirm && (
              <button
                type="button"
                disabled={disabled}
                onClick={onQuickConfirm}
                className="inline-flex items-center gap-1.5 rounded-xl bg-orange-600 px-3.5 py-2 text-xs font-semibold text-white shadow-2xs transition hover:bg-orange-700 disabled:opacity-50"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                {preview.requires_high_value_confirm
                  ? `Yes, confirm ₹${preview.total_amount} order`
                  : `Yes, place order (₹${preview.total_amount})`}
              </button>
            )}
            {onQuickEdit && (
              <button
                type="button"
                disabled={disabled}
                onClick={() => onQuickEdit("Make it two")}
                className="rounded-xl border border-stone-200 bg-white px-3 py-2 text-xs font-medium text-stone-700 transition hover:bg-stone-50 disabled:opacity-50"
              >
                Make it two
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
