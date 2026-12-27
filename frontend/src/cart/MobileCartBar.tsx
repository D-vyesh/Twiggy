import { useState } from "react";
import { ChevronRight, ShoppingBag } from "lucide-react";
import { useCart } from "../context/CartContext";
import { formatINR } from "../lib/format";
import { CloseButton, Drawer } from "../components/ui/Modal";
import { CartPanel } from "./CartPanel";

interface MobileCartBarProps {
  onCheckout: () => void;
  onBrowse: () => void;
}

export function MobileCartBar({ onCheckout, onBrowse }: MobileCartBarProps) {
  const { cart } = useCart();
  const [sheetOpen, setSheetOpen] = useState(false);

  if (!cart || cart.item_count === 0) return null;

  return (
    <>
      <div className="pointer-events-none fixed inset-x-0 bottom-[calc(4.35rem+env(safe-area-inset-bottom))] z-30 px-3 md:bottom-5 lg:hidden">
        <button
          type="button"
          onClick={() => setSheetOpen(true)}
          className="pointer-events-auto mx-auto flex w-full max-w-md animate-slide-up items-center justify-between gap-3 rounded-2xl bg-brand-gradient px-4 py-3 text-left text-white shadow-[0_16px_36px_-10px_rgba(234,88,12,0.75)] transition hover:brightness-105 active:scale-[0.99]"
        >
          <div className="flex min-w-0 items-center gap-3">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white/20 backdrop-blur">
              <ShoppingBag className="h-4 w-4" />
            </span>
            <div className="min-w-0 leading-tight">
              <p className="text-xs font-extrabold">
                {cart.item_count} {cart.item_count === 1 ? "item" : "items"} · {formatINR(cart.subtotal)}
              </p>
              {cart.restaurant_name && (
                <p className="truncate text-[11px] text-white/85">From {cart.restaurant_name}</p>
              )}
            </div>
          </div>
          <span className="inline-flex shrink-0 items-center gap-1 rounded-xl bg-white/20 px-3 py-1.5 text-xs font-bold backdrop-blur">
            View cart <ChevronRight className="h-3.5 w-3.5" />
          </span>
        </button>
      </div>

      <Drawer
        open={sheetOpen}
        onClose={() => setSheetOpen(false)}
        side="bottom"
        labelledBy="mobile-cart-sheet"
        className="max-h-[85vh]"
      >
        <div className="relative flex flex-1 flex-col overflow-hidden">
          <span id="mobile-cart-sheet" className="sr-only">
            Your shopping cart
          </span>
          <CloseButton
            onClick={() => setSheetOpen(false)}
            label="Close cart"
            className="absolute right-3 top-2 z-10"
          />
          <CartPanel
            embedded
            onBrowse={() => {
              setSheetOpen(false);
              onBrowse();
            }}
            onCheckout={() => {
              setSheetOpen(false);
              onCheckout();
            }}
          />
        </div>
      </Drawer>
    </>
  );
}
