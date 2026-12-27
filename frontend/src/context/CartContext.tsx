import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useAuth } from "./AuthContext";
import { useToast } from "./ToastContext";
import {
  ApiClientError,
  addCartItem,
  clearCartRequest,
  fetchCart,
  updateCartItem,
} from "../lib/api";
import type { Cart } from "../lib/types";

interface CartContextValue {
  cart: Cart | null;
  loading: boolean;
  pending: Record<string, boolean>;
  quantityOf: (dishId: string) => number;
  add: (dishId: string, dishName?: string, quantity?: number) => Promise<void>;
  setQuantity: (dishId: string, quantity: number) => Promise<void>;
  remove: (dishId: string) => Promise<void>;
  clear: () => Promise<void>;
  refresh: () => Promise<void>;
  replaceFromServer: (cart: Cart) => void;
}

const CartContext = createContext<CartContextValue | null>(null);

const FRIENDLY_TITLES: Record<string, string> = {
  ALLERGEN_CONFLICT: "Blocked: allergen guardrail",
  DIET_VIOLATION: "Blocked: diet guardrail",
  RESTAURANT_CLOSED: "This restaurant is closed",
  CART_RESTAURANT_MISMATCH: "Your cart has items from another restaurant",
  DISH_NOT_FOUND: "Dish not available",
  INVALID_QUANTITY: "Invalid quantity",
};

export function CartProvider({ children }: { children: ReactNode }) {
  const { token, user } = useAuth();
  const toast = useToast();
  const [cart, setCart] = useState<Cart | null>(null);
  const [loading, setLoading] = useState(false);
  const [pending, setPending] = useState<Record<string, boolean>>({});

  const refresh = useCallback(async () => {
    if (!token) return;
    try {
      setCart(await fetchCart(token));
    } catch {
      /* non-fatal: keep previous cart */
    }
  }, [token]);

  useEffect(() => {
    if (!token || !user) {
      setCart(null);
      return;
    }
    let active = true;
    setLoading(true);
    fetchCart(token)
      .then((c) => active && setCart(c))
      .catch(() => active && setCart(null))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
    // re-fetch when profile changes (budget/diet affect cart flags)
  }, [token, user]);

  const withPending = useCallback(async (key: string, fn: () => Promise<void>) => {
    setPending((p) => ({ ...p, [key]: true }));
    try {
      await fn();
    } finally {
      setPending((p) => {
        const next = { ...p };
        delete next[key];
        return next;
      });
    }
  }, []);

  const add = useCallback(
    async (dishId: string, dishName?: string, quantity = 1) => {
      if (!token) return;
      await withPending(dishId, async () => {
        try {
          const next = await addCartItem(token, dishId, quantity);
          setCart(next);
          toast.success(dishName ? `${dishName} added` : "Added to cart", {
            description: next.restaurant_name ? `From ${next.restaurant_name}` : undefined,
            duration: 2200,
          });
        } catch (err) {
          if (err instanceof ApiClientError && err.code === "CART_RESTAURANT_MISMATCH") {
            toast.warning(FRIENDLY_TITLES.CART_RESTAURANT_MISMATCH, {
              description: "A cart can only hold dishes from one restaurant.",
              action: {
                label: "Start a new cart",
                onClick: () => {
                  void withPending(dishId, async () => {
                    try {
                      const replaced = await addCartItem(token, dishId, quantity, true);
                      setCart(replaced);
                      toast.success("New cart started", { description: dishName });
                    } catch (e) {
                      toast.error("Couldn't replace cart", { description: e instanceof Error ? e.message : undefined });
                    }
                  });
                },
              },
            });
            return;
          }
          const code = err instanceof ApiClientError ? err.code : undefined;
          toast.error((code && FRIENDLY_TITLES[code]) || "Couldn't add to cart", {
            description: err instanceof Error ? err.message : undefined,
          });
        }
      });
    },
    [token, toast, withPending]
  );

  const setQuantity = useCallback(
    async (dishId: string, quantity: number) => {
      if (!token) return;
      await withPending(dishId, async () => {
        try {
          setCart(await updateCartItem(token, dishId, Math.max(0, quantity)));
        } catch (err) {
          toast.error("Couldn't update cart", { description: err instanceof Error ? err.message : undefined });
        }
      });
    },
    [token, toast, withPending]
  );

  const remove = useCallback((dishId: string) => setQuantity(dishId, 0), [setQuantity]);

  const clear = useCallback(async () => {
    if (!token) return;
    await withPending("__clear__", async () => {
      try {
        setCart(await clearCartRequest(token));
        toast.info("Cart cleared");
      } catch (err) {
        toast.error("Couldn't clear cart", { description: err instanceof Error ? err.message : undefined });
      }
    });
  }, [token, toast, withPending]);

  const quantityOf = useCallback(
    (dishId: string) => cart?.items.find((i) => i.dish_id === dishId)?.quantity ?? 0,
    [cart]
  );

  const value = useMemo<CartContextValue>(
    () => ({
      cart,
      loading,
      pending,
      quantityOf,
      add,
      setQuantity,
      remove,
      clear,
      refresh,
      replaceFromServer: setCart,
    }),
    [cart, loading, pending, quantityOf, add, setQuantity, remove, clear, refresh]
  );

  return <CartContext.Provider value={value}>{children}</CartContext.Provider>;
}

export function useCart(): CartContextValue {
  const ctx = useContext(CartContext);
  if (!ctx) throw new Error("useCart must be used inside CartProvider");
  return ctx;
}
