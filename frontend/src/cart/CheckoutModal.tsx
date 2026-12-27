import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  KeyRound,
  MapPin,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Store,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useCart } from "../context/CartContext";
import { useToast } from "../context/ToastContext";
import { placeOrderRequest, previewOrderRequest } from "../lib/api";
import { cn } from "../lib/cn";
import { formatINR } from "../lib/format";
import { useNow } from "../lib/hooks";
import type { Order, OrderPreview } from "../lib/types";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Skeleton } from "../components/ui/Feedback";
import { DishImage, VegMark } from "../components/ui/Food";
import { CloseButton, Modal } from "../components/ui/Modal";

interface CheckoutModalProps {
  open: boolean;
  onClose: () => void;
  onOrderPlaced: (order: Order) => void;
}

function formatCountdown(seconds: number): string {
  const safe = Math.max(0, seconds);
  const mins = Math.floor(safe / 60);
  const secs = safe % 60;
  return `${mins}:${secs.toString().padStart(2, "0")}`;
}

export function CheckoutModal({ open, onClose, onOrderPlaced }: CheckoutModalProps) {
  const { token } = useAuth();
  const { refresh: refreshCart } = useCart();
  const toast = useToast();

  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [loading, setLoading] = useState(false);
  const [placing, setPlacing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmHighValue, setConfirmHighValue] = useState(false);

  const loadPreview = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    setConfirmHighValue(false);
    try {
      const next = await previewOrderRequest(token);
      setPreview(next);
    } catch (err) {
      setPreview(null);
      setError(err instanceof Error ? err.message : "Could not generate order preview");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    if (open) {
      void loadPreview();
    } else {
      setPreview(null);
      setError(null);
      setConfirmHighValue(false);
    }
  }, [open, loadPreview]);

  const now = useNow(1000, open && Boolean(preview));
  const secondsLeft = preview
    ? Math.max(0, Math.floor((new Date(preview.expires_at).getTime() - now) / 1000))
    : 0;
  const expired = Boolean(preview && secondsLeft <= 0);

  const handlePlaceOrder = async () => {
    if (!token || !preview) return;
    setPlacing(true);
    setError(null);
    try {
      const order = await placeOrderRequest(token, preview.confirmation_id, confirmHighValue);
      await refreshCart();
      toast.success("Order placed!", {
        description: `${order.restaurant_name} · arriving in ~${order.eta_minutes} min`,
      });
      onOrderPlaced(order);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Order placement failed");
    } finally {
      setPlacing(false);
    }
  };

  return (
    <Modal open={open} onClose={onClose} labelledBy="checkout-title" className="sm:max-w-lg">
      <div className="p-6 sm:p-7">
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-brand-600 dark:text-brand-400">
              <ShieldCheck className="h-3.5 w-3.5" /> Confirmation-gated checkout
            </div>
            <h2 id="checkout-title" className="mt-1 text-xl font-extrabold text-stone-900 dark:text-white">
              Review your order
            </h2>
          </div>
          <CloseButton onClick={onClose} label="Close checkout" />
        </div>

        {loading ? (
          <div className="mt-5 space-y-3">
            <Skeleton className="h-16 w-full" />
            <Skeleton className="h-28 w-full" />
            <Skeleton className="h-12 w-full" />
          </div>
        ) : error && !preview ? (
          <div className="mt-5 space-y-4">
            <div className="rounded-2xl border border-red-200 bg-red-50 p-4 text-sm font-medium text-red-800 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
              {error}
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="ghost" size="sm" onClick={onClose}>
                Close
              </Button>
              <Button size="sm" onClick={() => void loadPreview()} leftIcon={<RefreshCw className="h-4 w-4" />}>
                Retry preview
              </Button>
            </div>
          </div>
        ) : preview ? (
          <div className="mt-5 space-y-4">
            {/* Restaurant & delivery info */}
            <div className="space-y-2.5 rounded-2xl border border-stone-200/80 bg-stone-50/70 p-4 dark:border-white/10 dark:bg-white/[0.03]">
              <div className="flex items-center justify-between gap-2">
                <div className="flex min-w-0 items-center gap-2">
                  <Store className="h-4 w-4 shrink-0 text-brand-500" />
                  <span className="truncate text-sm font-bold text-stone-900 dark:text-white">
                    {preview.restaurant_name}
                  </span>
                </div>
                <Badge tone="brand">
                  <Clock className="h-3 w-3" /> ~{preview.eta_minutes} min ETA
                </Badge>
              </div>
              <div className="flex items-start gap-2 text-xs text-stone-600 dark:text-stone-300">
                <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-stone-400" />
                <span>Delivering to <strong className="text-stone-900 dark:text-white">{preview.delivery_address}</strong></span>
              </div>
            </div>

            {/* Items breakdown */}
            <div className="rounded-2xl border border-stone-200/80 p-4 dark:border-white/10">
              <p className="text-[11px] font-bold uppercase tracking-wider text-stone-400">
                Order items ({preview.items.reduce((acc, i) => acc + i.quantity, 0)})
              </p>
              <ul className="mt-2.5 divide-y divide-stone-100 dark:divide-white/[0.06]">
                {preview.items.map((item) => (
                  <li key={item.dish_id} className="flex items-center justify-between gap-3 py-2 text-sm">
                    <div className="flex min-w-0 items-center gap-2.5">
                      <DishImage
                        src={item.image_url}
                        alt={item.dish_name}
                        className="h-10 w-10 shrink-0 rounded-xl ring-1 ring-stone-200/70 dark:ring-white/10"
                        emojiClassName="text-base"
                      />
                      <VegMark type={item.veg_type} />
                      <span className="truncate font-medium text-stone-800 dark:text-stone-200">
                        {item.dish_name}
                      </span>
                      <span className="shrink-0 text-xs font-semibold text-stone-400">×{item.quantity}</span>
                    </div>
                    <span className="shrink-0 font-bold tabular-nums text-stone-900 dark:text-white">
                      {formatINR(item.line_total)}
                    </span>
                  </li>
                ))}
              </ul>
              <div className="mt-3 flex items-center justify-between border-t border-dashed border-stone-200 pt-3 dark:border-white/10">
                <span className="text-sm font-bold text-stone-700 dark:text-stone-200">Total amount</span>
                <span className="font-display text-xl font-extrabold tabular-nums text-stone-900 dark:text-white">
                  {formatINR(preview.total_amount)}
                </span>
              </div>
            </div>

            {/* Confirmation ID & Expiry */}
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-stone-200/80 bg-cream/70 px-3.5 py-2.5 text-xs dark:border-white/10 dark:bg-white/[0.03]">
              <div className="flex min-w-0 items-center gap-2">
                <KeyRound className="h-3.5 w-3.5 shrink-0 text-brand-600 dark:text-brand-400" />
                <span className="text-stone-500 dark:text-stone-400">Confirmation ID:</span>
                <code className="truncate rounded-md bg-white px-2 py-0.5 font-mono text-[11px] font-semibold text-stone-800 ring-1 ring-stone-200/80 dark:bg-white/10 dark:text-stone-200 dark:ring-white/10">
                  {preview.confirmation_id}
                </code>
              </div>
              <Badge tone={expired ? "danger" : secondsLeft < 60 ? "warning" : "success"}>
                {expired ? "Expired" : `${formatCountdown(secondsLeft)} left`}
              </Badge>
            </div>

            {/* Budget / High-value warnings */}
            {preview.budget_warning && (
              <div className="flex items-start gap-2.5 rounded-2xl border border-amber-200 bg-amber-50/90 p-3.5 text-xs font-medium text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400" />
                <span>{preview.budget_warning}</span>
              </div>
            )}

            {preview.requires_high_value_confirm && (
              <div className="space-y-2.5 rounded-2xl border border-red-200 bg-red-50/90 p-4 dark:border-red-500/30 dark:bg-red-500/10">
                <div className="flex items-start gap-2.5 text-xs font-semibold text-red-900 dark:text-red-200">
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-red-600 dark:text-red-400" />
                  <span>
                    {preview.high_value_warning ??
                      "Orders above ₹2,000 require an explicit second confirmation in code."}
                  </span>
                </div>
                <label className="flex cursor-pointer select-none items-center gap-2.5 rounded-xl bg-white/80 px-3 py-2 text-xs font-bold text-stone-900 ring-1 ring-red-200/80 dark:bg-white/[0.06] dark:text-white dark:ring-red-500/30">
                  <input
                    type="checkbox"
                    checked={confirmHighValue}
                    onChange={(e) => setConfirmHighValue(e.target.checked)}
                    className="h-4 w-4 rounded border-stone-300 accent-brand-600"
                  />
                  I explicitly confirm placing this order of {formatINR(preview.total_amount)}
                </label>
              </div>
            )}

            {error && (
              <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-semibold text-red-800 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
                {error}
              </div>
            )}

            {/* Actions */}
            <div className="flex flex-col-reverse gap-2.5 pt-1 sm:flex-row sm:justify-end">
              <Button variant="ghost" onClick={onClose} disabled={placing}>
                Keep editing
              </Button>
              {expired ? (
                <Button onClick={() => void loadPreview()} leftIcon={<RefreshCw className="h-4 w-4" />}>
                  Refresh confirmation ID
                </Button>
              ) : (
                <Button
                  onClick={() => void handlePlaceOrder()}
                  loading={placing}
                  disabled={preview.requires_high_value_confirm && !confirmHighValue}
                  leftIcon={<CheckCircle2 className="h-4 w-4" />}
                  className={cn("sm:min-w-48")}
                >
                  Yes, place order · {formatINR(preview.total_amount)}
                </Button>
              )}
            </div>
          </div>
        ) : null}
      </div>
    </Modal>
  );
}
