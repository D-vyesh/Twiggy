import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Clock,
  Copy,
  Link2,
  Loader2,
  MapPin,
  Minus,
  Plus,
  Radio,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  UserPlus,
  Users,
  XCircle,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import {
  addGroupItemRequest,
  cancelGroupOrderRequest,
  createGroupOrderRequest,
  fetchGroupOrderRequest,
  fetchMenu,
  joinGroupOrderRequest,
  listGroupOrdersRequest,
  placeGroupOrderRequest,
  previewGroupOrderRequest,
  searchRestaurants,
  streamGroupOrderEvents,
  updateGroupItemRequest,
} from "../lib/api";
import { cn } from "../lib/cn";
import { formatINR, STATUS_LABELS } from "../lib/format";
import {
  allergenLabel,
  DIET_LABELS,
  type DietType,
  type Dish,
  type GroupOrder,
  type GroupOrderPreview,
  type GroupSafetyMode,
  type Menu,
  type Order,
  type Restaurant,
} from "../lib/types";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Avatar, DishImage, VegMark } from "../components/ui/Food";
import { OrderTimelineCard } from "../orders/OrderTimeline";

interface GroupOrderPanelProps {
  initialInviteCode?: string | null;
  onConsumeInviteCode?: () => void;
  onOrderPlaced: (order: Order) => void;
  onCancelPlacedOrder: (orderId: string) => Promise<void>;
}

function extractShareCode(input: string): string {
  const trimmed = input.trim();
  if (!trimmed) return "";
  try {
    if (trimmed.includes("://") || trimmed.includes("group=")) {
      const url = new URL(trimmed.startsWith("http") ? trimmed : `https://example.local/${trimmed.replace(/^\/+/, "")}`);
      const q = url.searchParams.get("group");
      if (q) return q.trim().toUpperCase();
    }
  } catch {
    /* fall back to regex */
  }
  const match = trimmed.match(/GRP-[A-Z0-9]{6}/i);
  if (match) return match[0].toUpperCase();
  return trimmed.toUpperCase();
}

function dishCompatibleWithPolicy(
  dish: Dish,
  effectiveDiet: DietType,
  blockedAllergens: string[],
): { ok: boolean; reason: string | null } {
  const blocked = new Set(blockedAllergens.map((a) => a.toLowerCase()));
  const dishAllergens = new Set((dish.allergens ?? []).map((a) => a.toLowerCase()));
  if (dish.veg_type === "egg") dishAllergens.add("egg");

  const hits = [...blocked].filter((a) => dishAllergens.has(a));
  if (hits.length > 0) {
    return { ok: false, reason: `Contains ${hits.map(allergenLabel).join(", ")}` };
  }

  if (effectiveDiet === "jain" && (dish.veg_type !== "veg" || !dish.jain_friendly)) {
    return { ok: false, reason: "Not Jain-friendly" };
  }
  if (effectiveDiet === "veg" && dish.veg_type !== "veg") {
    return { ok: false, reason: `Not vegetarian (${dish.veg_type})` };
  }
  if (effectiveDiet === "eggetarian" && dish.veg_type !== "veg" && dish.veg_type !== "egg") {
    return { ok: false, reason: "Non-veg dish" };
  }
  return { ok: true, reason: null };
}

export function GroupOrderPanel({
  initialInviteCode,
  onConsumeInviteCode,
  onOrderPlaced,
  onCancelPlacedOrder,
}: GroupOrderPanelProps) {
  const { token, user } = useAuth();
  const toast = useToast();

  const [myGroups, setMyGroups] = useState<GroupOrder[]>([]);
  const [activeGroup, setActiveGroup] = useState<GroupOrder | null>(null);
  const [sseConnected, setSseConnected] = useState(false);

  const [openRestaurants, setOpenRestaurants] = useState<Restaurant[]>([]);
  const [selectedRestId, setSelectedRestId] = useState("");
  const [groupTitle, setGroupTitle] = useState("Team Feast");
  const [safetyMode, setSafetyMode] = useState<GroupSafetyMode>("shared_strict");
  const [creating, setCreating] = useState(false);
  const [showCreateForm, setShowCreateForm] = useState(false);

  const [joinInput, setJoinInput] = useState("");
  const [joining, setJoining] = useState(false);

  const [menu, setMenu] = useState<Menu | null>(null);
  const [menuSearch, setMenuSearch] = useState("");
  const [menuLoading, setMenuLoading] = useState(false);
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [copiedLink, setCopiedLink] = useState(false);

  const [preview, setPreview] = useState<GroupOrderPreview | null>(null);
  const [highValueAck, setHighValueAck] = useState(false);
  const [previewing, setPreviewing] = useState(false);
  const [placing, setPlacing] = useState(false);

  const refreshMyGroups = useCallback(async () => {
    if (!token) return;
    try {
      const list = await listGroupOrdersRequest(token);
      setMyGroups(list);
      setActiveGroup((prev) => {
        if (!prev) return list[0] ?? null;
        return list.find((g) => g.share_code === prev.share_code) ?? prev;
      });
    } catch {
      /* ignore */
    }
  }, [token]);

  useEffect(() => {
    void refreshMyGroups();
  }, [refreshMyGroups]);

  // Load open restaurants in user's city for the "Start Group Order" form
  useEffect(() => {
    if (!token || !user) return;
    let active = true;
    searchRestaurants(token, {
      city: user.city,
      include_closed: false,
      safe_only: false,
      limit: 50,
    })
      .then((list) => {
        if (!active) return;
        const open = list.filter((r) => r.is_open);
        setOpenRestaurants(open);
        setSelectedRestId((prev) => (prev && open.some((r) => r.id === prev) ? prev : open[0]?.id ?? ""));
      })
      .catch(() => {
        /* ignore */
      });
    return () => {
      active = false;
    };
  }, [token, user]);

  // Automatically join when user arrives via a shared link (?group=GRP-XXXXXX)
  const handleJoinCode = useCallback(
    async (raw: string) => {
      if (!token) return;
      const code = extractShareCode(raw);
      if (!code) return;
      setJoining(true);
      try {
        const joined = await joinGroupOrderRequest(token, code);
        setActiveGroup(joined);
        setShowCreateForm(false);
        setJoinInput("");
        setPreview(null);
        await refreshMyGroups();
        toast.success(`Joined ${joined.title}`, {
          description: `${joined.restaurant_name} · merged diet: ${DIET_LABELS[joined.merged_diet]}`,
        });
      } catch (err) {
        // Fallback: allow viewing closed group if already placed
        try {
          const existing = await fetchGroupOrderRequest(token, code);
          setActiveGroup(existing);
          setShowCreateForm(false);
        } catch {
          toast.error("Couldn't join group order", {
            description: err instanceof Error ? err.message : undefined,
          });
        }
      } finally {
        setJoining(false);
      }
    },
    [token, toast, refreshMyGroups]
  );

  useEffect(() => {
    if (!initialInviteCode || !token) return;
    onConsumeInviteCode?.();
    void handleJoinCode(initialInviteCode);
  }, [initialInviteCode, token, onConsumeInviteCode, handleJoinCode]);

  // Live SSE subscription for the currently opened Group Order
  const activeCode = activeGroup?.share_code ?? null;
  const activeIsOpen = activeGroup?.status === "OPEN";

  useEffect(() => {
    if (!token || !activeCode || !activeIsOpen) {
      setSseConnected(false);
      return;
    }
    const controller = new AbortController();
    setSseConnected(true);

    streamGroupOrderEvents(
      token,
      activeCode,
      (eventName, payload) => {
        if (
          (eventName === "group_updated" || eventName === "group_terminal") &&
          payload &&
          typeof payload === "object"
        ) {
          const updated = payload as GroupOrder;
          setActiveGroup(updated);
          setMyGroups((prev) => {
            const exists = prev.some((g) => g.share_code === updated.share_code);
            return exists
              ? prev.map((g) => (g.share_code === updated.share_code ? updated : g))
              : [updated, ...prev];
          });
          if (eventName === "group_terminal") {
            setSseConnected(false);
            setPreview(null);
            if (updated.placed_order) {
              onOrderPlaced(updated.placed_order);
            }
          }
        }
      },
      controller.signal
    )
      .catch(() => {
        /* ignore disconnect */
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setSseConnected(false);
        }
      });

    return () => {
      controller.abort();
      setSseConnected(false);
    };
  }, [token, activeCode, activeIsOpen, onOrderPlaced]);

  // Fetch menu for the active open group's restaurant
  const activeRestaurantId = activeGroup?.restaurant_id ?? null;
  useEffect(() => {
    if (!token || !activeRestaurantId || !activeIsOpen) {
      setMenu(null);
      return;
    }
    let mounted = true;
    setMenuLoading(true);
    fetchMenu(token, activeRestaurantId)
      .then((m) => mounted && setMenu(m))
      .catch(() => mounted && setMenu(null))
      .finally(() => mounted && setMenuLoading(false));
    return () => {
      mounted = false;
    };
  }, [token, activeRestaurantId, activeIsOpen]);

  const handleCreate = async () => {
    if (!token || !selectedRestId) return;
    setCreating(true);
    try {
      const created = await createGroupOrderRequest(token, {
        restaurant_id: selectedRestId,
        title: groupTitle.trim() || "Team Feast",
        safety_mode: safetyMode,
      });
      setActiveGroup(created);
      setShowCreateForm(false);
      setPreview(null);
      await refreshMyGroups();
      toast.success("Group order created!", {
        description: `Share code ${created.share_code} with friends so they can add dishes.`,
      });
    } catch (err) {
      toast.error("Couldn't create group order", {
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setCreating(false);
    }
  };

  const handleCopyInviteLink = async (shareCode: string) => {
    const url = `${window.location.origin}/?group=${shareCode}#group`;
    try {
      await navigator.clipboard.writeText(url);
      setCopiedLink(true);
      toast.success("Invite link copied!", { description: url });
      window.setTimeout(() => setCopiedLink(false), 2000);
    } catch {
      toast.info("Share this code with friends", { description: shareCode });
    }
  };

  const handleAddItem = async (dish: Dish) => {
    if (!token || !activeGroup) return;
    setBusyKey(dish.id);
    try {
      const updated = await addGroupItemRequest(token, activeGroup.share_code, dish.id, 1);
      setActiveGroup(updated);
      setPreview(null);
      toast.success(`Added ${dish.name} to group cart`);
    } catch (err) {
      toast.error("Blocked by group guardrail", {
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handleUpdateItem = async (itemId: string, nextQty: number) => {
    if (!token || !activeGroup) return;
    setBusyKey(itemId);
    try {
      const updated = await updateGroupItemRequest(token, activeGroup.share_code, itemId, nextQty);
      setActiveGroup(updated);
      setPreview(null);
    } catch (err) {
      toast.error("Couldn't update group item", {
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setBusyKey(null);
    }
  };

  const handlePreview = async () => {
    if (!token || !activeGroup) return;
    setPreviewing(true);
    setHighValueAck(false);
    try {
      const next = await previewGroupOrderRequest(token, activeGroup.share_code);
      setPreview(next);
    } catch (err) {
      toast.error("Couldn't preview group order", {
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setPreviewing(false);
    }
  };

  const handlePlace = async () => {
    if (!token || !activeGroup || !preview) return;
    setPlacing(true);
    try {
      const placed = await placeGroupOrderRequest(
        token,
        activeGroup.share_code,
        preview.confirmation_id,
        preview.requires_high_value_confirm ? highValueAck : false
      );
      setActiveGroup(placed.group_order);
      setPreview(null);
      onOrderPlaced(placed.order);
      await refreshMyGroups();
      toast.success(`Group order placed! (#${placed.order.id})`, {
        description: `${placed.order.restaurant_name} · ${formatINR(placed.order.total_amount)}`,
      });
    } catch (err) {
      toast.error("Couldn't place group order", {
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setPlacing(false);
    }
  };

  const handleCancelGroup = async () => {
    if (!token || !activeGroup) return;
    setBusyKey("__cancel__");
    try {
      const cancelled = await cancelGroupOrderRequest(token, activeGroup.share_code);
      setActiveGroup(cancelled);
      setPreview(null);
      await refreshMyGroups();
      toast.info("Group order cancelled");
    } catch (err) {
      toast.error("Couldn't cancel group order", {
        description: err instanceof Error ? err.message : undefined,
      });
    } finally {
      setBusyKey(null);
    }
  };

  const filteredMenuDishes = useMemo(() => {
    if (!menu || !activeGroup || !user) return [];
    const q = menuSearch.trim().toLowerCase();
    const effDiet =
      activeGroup.safety_mode === "individual" ? user.diet : activeGroup.merged_diet;
    const effAllergens =
      activeGroup.safety_mode === "individual" ? user.allergens : activeGroup.merged_allergens;

    return menu.dishes
      .filter((d) => !q || d.name.toLowerCase().includes(q))
      .map((d) => ({ dish: d, safety: dishCompatibleWithPolicy(d, effDiet, effAllergens) }))
      .sort((a, b) => Number(b.safety.ok) - Number(a.safety.ok) || b.dish.rating - a.dish.rating);
  }, [menu, menuSearch, activeGroup, user]);

  return (
    <div className="space-y-6">
      {/* Header & Join Bar */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-brand-50 px-3 py-1 text-xs font-bold text-brand-700 dark:bg-brand-500/15 dark:text-brand-300">
            <Users className="h-3.5 w-3.5" /> Collaborative Group Orders · Live SSE
          </div>
          <h1 className="mt-2 text-2xl font-extrabold text-stone-900 sm:text-3xl dark:text-white">
            Order together, <span className="text-brand-gradient">safely merged</span>
          </h1>
          <p className="mt-1 text-sm text-stone-500 dark:text-stone-400">
            Share one link so friends add dishes in real time while Twiggy automatically merges diets and allergens in code.
          </p>
        </div>

        <Button
          size="sm"
          onClick={() => setShowCreateForm((v) => !v)}
          leftIcon={<Plus className="h-4 w-4" />}
        >
          {showCreateForm ? "Close form" : "Start group order"}
        </Button>
      </div>

      {/* Join via code / link bar */}
      <div className="card flex flex-col gap-3 p-4 sm:flex-row sm:items-center">
        <div className="flex flex-1 items-center gap-2 rounded-xl border border-stone-200/90 bg-stone-50 px-3 py-2 dark:border-white/10 dark:bg-white/[0.04]">
          <Link2 className="h-4 w-4 shrink-0 text-stone-400" />
          <input
            type="text"
            value={joinInput}
            onChange={(e) => setJoinInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && joinInput.trim()) void handleJoinCode(joinInput);
            }}
            placeholder="Paste a friend's invite link or share code (e.g. GRP-A1B2C3)…"
            className="w-full bg-transparent text-xs font-medium text-stone-900 placeholder:text-stone-400 focus:outline-none dark:text-white"
          />
        </div>
        <Button
          size="sm"
          variant="outline"
          loading={joining}
          disabled={!joinInput.trim()}
          leftIcon={<UserPlus className="h-4 w-4" />}
          onClick={() => void handleJoinCode(joinInput)}
        >
          Join group
        </Button>
      </div>

      {/* Create Group Order Form */}
      {(showCreateForm || (!activeGroup && myGroups.length === 0)) && (
        <section className="card space-y-4 p-5">
          <h2 className="text-base font-extrabold text-stone-900 dark:text-white">
            Create a new Group Order
          </h2>

          <div className="grid gap-4 sm:grid-cols-2">
            <label className="space-y-1.5 text-xs font-semibold text-stone-700 dark:text-stone-200">
              <span>Group name</span>
              <input
                type="text"
                value={groupTitle}
                onChange={(e) => setGroupTitle(e.target.value)}
                maxLength={120}
                className="w-full rounded-xl border border-stone-200 bg-white px-3 py-2.5 text-sm font-medium text-stone-900 focus:border-brand-400 focus:outline-none dark:border-white/10 dark:bg-night-700 dark:text-white"
              />
            </label>

            <label className="space-y-1.5 text-xs font-semibold text-stone-700 dark:text-stone-200">
              <span>Open restaurant in {user?.city ?? "your city"}</span>
              <select
                value={selectedRestId}
                onChange={(e) => setSelectedRestId(e.target.value)}
                className="w-full rounded-xl border border-stone-200 bg-white px-3 py-2.5 text-sm font-medium text-stone-900 focus:border-brand-400 focus:outline-none dark:border-white/10 dark:bg-night-700 dark:text-white"
              >
                {openRestaurants.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name} ({r.cuisine} · ★{r.rating.toFixed(1)} · ~{r.estimated_eta_minutes}m)
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="space-y-1.5">
            <span className="text-xs font-semibold text-stone-700 dark:text-stone-200">
              Multi-user guardrail mode
            </span>
            <div className="grid gap-2.5 sm:grid-cols-2">
              {(
                [
                  {
                    id: "shared_strict",
                    title: "Shared Strict (Recommended)",
                    desc: "Merges every participant to the strictest diet (Jain > Veg > Egg > Non-Veg) & blocks all allergens combined.",
                  },
                  {
                    id: "individual",
                    title: "Individual Per-Person",
                    desc: "Each friend adds dishes checked against their own diet & allergen profile while tracking individual splits.",
                  },
                ] as const
              ).map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setSafetyMode(opt.id)}
                  className={cn(
                    "rounded-2xl border p-3.5 text-left transition",
                    safetyMode === opt.id
                      ? "border-brand-400 bg-brand-50/70 ring-2 ring-brand-500/20 dark:border-brand-500 dark:bg-brand-500/15"
                      : "border-stone-200 hover:border-stone-300 dark:border-white/10 dark:hover:border-white/20"
                  )}
                >
                  <div className="text-xs font-extrabold text-stone-900 dark:text-white">
                    {opt.title}
                  </div>
                  <p className="mt-1 text-[11px] leading-relaxed text-stone-600 dark:text-stone-300">
                    {opt.desc}
                  </p>
                </button>
              ))}
            </div>
          </div>

          <div className="flex justify-end">
            <Button
              size="sm"
              loading={creating}
              disabled={!selectedRestId}
              leftIcon={<Users className="h-4 w-4" />}
              onClick={() => void handleCreate()}
            >
              Create &amp; get invite link
            </Button>
          </div>
        </section>
      )}

      {/* Switcher pills for user's groups */}
      {myGroups.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] font-bold uppercase tracking-wider text-stone-400">
            Your groups:
          </span>
          {myGroups.map((g) => (
            <button
              key={g.share_code}
              type="button"
              onClick={() => {
                setActiveGroup(g);
                setPreview(null);
              }}
              className={cn(
                "inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-bold transition",
                activeGroup?.share_code === g.share_code
                  ? "border-brand-400 bg-brand-50 text-brand-800 dark:border-brand-500 dark:bg-brand-500/20 dark:text-brand-200"
                  : "border-stone-200 bg-white text-stone-700 hover:border-brand-300 dark:border-white/10 dark:bg-white/[0.04] dark:text-stone-200"
              )}
            >
              <span>{g.title}</span>
              <code className="font-mono text-[10px] opacity-75">{g.share_code}</code>
              <Badge
                tone={
                  g.status === "PLACED"
                    ? "success"
                    : g.status === "CANCELLED"
                      ? "danger"
                      : "brand"
                }
                size="sm"
              >
                {g.status}
              </Badge>
            </button>
          ))}
        </div>
      )}

      {/* Active Group Order Room */}
      {activeGroup && (
        <section className="card space-y-5 p-5 sm:p-6">
          {/* Top metadata & invite sharing */}
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-stone-100 pb-4 dark:border-white/[0.06]">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-extrabold text-stone-900 dark:text-white">
                  {activeGroup.title}
                </h2>
                <Badge
                  tone={
                    activeGroup.status === "PLACED"
                      ? "success"
                      : activeGroup.status === "CANCELLED"
                        ? "danger"
                        : "brand"
                  }
                >
                  {activeGroup.status}
                </Badge>
                {sseConnected && (
                  <Badge tone="success" size="sm">
                    <Radio className="h-2.5 w-2.5 animate-pulse" /> LIVE SSE
                  </Badge>
                )}
              </div>
              <p className="mt-1 text-xs text-stone-500 dark:text-stone-400">
                <strong className="text-stone-800 dark:text-stone-200">
                  {activeGroup.restaurant_name}
                </strong>{" "}
                ({activeGroup.restaurant_cuisine} · {activeGroup.restaurant_city}) · Host:{" "}
                {activeGroup.host_name} · ~{activeGroup.estimated_eta_minutes}m ETA
              </p>
              <p className="mt-1 flex items-center gap-1.5 text-[11px] text-stone-500 dark:text-stone-400">
                <MapPin className="h-3 w-3 text-brand-500" />
                Delivering to host&apos;s verified address: {activeGroup.delivery_address}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => void handleCopyInviteLink(activeGroup.share_code)}
                className="inline-flex items-center gap-1.5 rounded-xl border border-brand-200 bg-brand-50 px-3 py-2 text-xs font-bold text-brand-700 transition hover:bg-brand-100 dark:border-brand-500/30 dark:bg-brand-500/15 dark:text-brand-200"
              >
                {copiedLink ? <Check className="h-3.5 w-3.5 text-emerald-500" /> : <Copy className="h-3.5 w-3.5" />}
                {copiedLink ? "Link copied!" : `Copy invite (${activeGroup.share_code})`}
              </button>

              {!activeGroup.is_member && activeGroup.status === "OPEN" && (
                <Button
                  size="xs"
                  loading={joining}
                  onClick={() => void handleJoinCode(activeGroup.share_code)}
                >
                  Join group
                </Button>
              )}

              {activeGroup.is_host && activeGroup.status === "OPEN" && (
                <Button
                  size="xs"
                  variant="outline"
                  loading={busyKey === "__cancel__"}
                  onClick={() => void handleCancelGroup()}
                >
                  Cancel group
                </Button>
              )}
            </div>
          </div>

          {/* Merged Guardrail Policy & Participants */}
          <div className="space-y-3 rounded-2xl border border-emerald-200/70 bg-emerald-50/50 p-4 dark:border-emerald-500/20 dark:bg-emerald-500/[0.06]">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1.5 text-xs">
                <ShieldCheck className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
                <span className="font-extrabold text-emerald-950 dark:text-emerald-200">
                  {activeGroup.safety_mode === "shared_strict"
                    ? "Merged Group Guardrails (Strict Shared):"
                    : "Individual Diet Guardrails:"}
                </span>
                <Badge tone="success">
                  Effective diet: {DIET_LABELS[activeGroup.merged_diet]}
                </Badge>
                {activeGroup.merged_allergens.length > 0 ? (
                  activeGroup.merged_allergens.map((a) => (
                    <Badge key={a} tone="danger">
                      No {allergenLabel(a).toLowerCase()}
                    </Badge>
                  ))
                ) : (
                  <Badge tone="neutral">No allergen blocks</Badge>
                )}
              </div>
              <span className="text-[11px] font-bold text-stone-500 dark:text-stone-400">
                {activeGroup.members.length}{" "}
                {activeGroup.members.length === 1 ? "participant" : "participants"}
              </span>
            </div>

            <div className="grid gap-2 sm:grid-cols-2">
              {activeGroup.members.map((m) => (
                <div
                  key={m.user_id}
                  className="flex items-center justify-between gap-2 rounded-xl bg-white/90 px-3 py-2 text-xs shadow-2xs dark:bg-white/[0.05]"
                >
                  <div className="flex min-w-0 items-center gap-2">
                    <Avatar name={m.name} size="sm" />
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <span className="truncate font-bold text-stone-900 dark:text-white">
                          {m.name}
                        </span>
                        {m.role === "host" && <Badge tone="brand" size="sm">Host</Badge>}
                      </div>
                      <div className="mt-0.5 flex flex-wrap gap-1 text-[10px] text-stone-500 dark:text-stone-400">
                        <span>{DIET_LABELS[m.diet]}</span>
                        {m.allergens.length > 0 && (
                          <span>· No {m.allergens.map(allergenLabel).join(", ")}</span>
                        )}
                      </div>
                    </div>
                  </div>
                  <div className="shrink-0 text-right">
                    <div className="font-bold tabular-nums text-stone-900 dark:text-white">
                      {formatINR(m.subtotal)}
                    </div>
                    <div className="text-[10px] text-stone-400">
                      {m.item_count} {m.item_count === 1 ? "item" : "items"}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Conflict Alert when a stricter friend joined after items were added */}
          {activeGroup.has_conflicts && activeGroup.status === "OPEN" && (
            <div className="flex items-start gap-2.5 rounded-2xl border border-red-200 bg-red-50/90 p-3.5 text-xs text-red-900 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-200">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
              <div>
                <p className="font-extrabold">
                  {activeGroup.conflict_count}{" "}
                  {activeGroup.conflict_count === 1 ? "dish conflicts" : "dishes conflict"} with the updated group guardrails!
                </p>
                <p className="mt-0.5">
                  A joined participant has a stricter diet or allergen profile. Remove the highlighted dish(es) below before checking out.
                </p>
              </div>
            </div>
          )}

          {/* Shared Cart Items */}
          <div className="space-y-2.5">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-extrabold text-stone-900 dark:text-white">
                Shared Cart ({activeGroup.item_count}{" "}
                {activeGroup.item_count === 1 ? "item" : "items"} · {formatINR(activeGroup.subtotal)})
              </h3>
              {activeGroup.requires_high_value_confirm && (
                <Badge tone="danger">High-value &gt; ₹2,000 (2-step confirm)</Badge>
              )}
            </div>

            {activeGroup.items.length === 0 ? (
              <p className="rounded-2xl border border-dashed border-stone-200 p-4 text-center text-xs text-stone-500 dark:border-white/10 dark:text-stone-400">
                No dishes added yet. Pick safe dishes from the menu below or invite friends to add theirs!
              </p>
            ) : (
              <div className="divide-y divide-stone-100 rounded-2xl border border-stone-200/80 dark:divide-white/[0.06] dark:border-white/10">
                {activeGroup.items.map((item) => {
                  const canEdit =
                    activeGroup.status === "OPEN" &&
                    (activeGroup.is_host || item.added_by_user_id === user?.id);
                  return (
                    <div
                      key={item.id}
                      className={cn(
                        "flex flex-wrap items-center justify-between gap-2.5 px-3.5 py-2.5 text-xs",
                        !item.is_safe && "bg-red-50/70 dark:bg-red-500/10"
                      )}
                    >
                      <DishImage
                        src={item.image_url}
                        alt={item.dish_name}
                        cuisine={activeGroup.restaurant_cuisine}
                        className="h-9 w-9 shrink-0 rounded-lg ring-1 ring-stone-200/70 dark:ring-white/10"
                        emojiClassName="text-sm"
                      />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <VegMark type={item.veg_type} className="h-3.5 w-3.5 [&>span]:h-1.5 [&>span]:w-1.5" />
                          <span className="truncate font-bold text-stone-900 dark:text-white">
                            {item.dish_name}
                          </span>
                          <span className="rounded-md bg-stone-100 px-1.5 py-0.5 text-[10px] font-semibold text-stone-600 dark:bg-white/10 dark:text-stone-300">
                            by {item.added_by_name}
                          </span>
                        </div>
                        {!item.is_safe && item.conflict_reason && (
                          <p className="mt-1 text-[11px] font-semibold text-red-600 dark:text-red-300">
                            ⚠ {item.conflict_reason}
                          </p>
                        )}
                      </div>

                      <div className="flex items-center gap-2.5">
                        <span className="font-bold tabular-nums text-stone-900 dark:text-white">
                          {formatINR(item.line_total)}
                        </span>
                        {canEdit && (
                          <div className="inline-flex items-center gap-1 rounded-xl border border-stone-200 bg-white p-0.5 dark:border-white/10 dark:bg-white/[0.05]">
                            <button
                              type="button"
                              disabled={busyKey === item.id}
                              onClick={() => void handleUpdateItem(item.id, item.quantity - 1)}
                              aria-label="Decrease quantity"
                              className="rounded-lg p-1 text-stone-600 hover:bg-stone-100 dark:text-stone-300 dark:hover:bg-white/10"
                            >
                              {item.quantity === 1 ? (
                                <Trash2 className="h-3 w-3 text-red-500" />
                              ) : (
                                <Minus className="h-3 w-3" />
                              )}
                            </button>
                            <span className="min-w-5 text-center font-bold tabular-nums">
                              {item.quantity}
                            </span>
                            <button
                              type="button"
                              disabled={busyKey === item.id || !item.is_safe}
                              onClick={() => void handleUpdateItem(item.id, item.quantity + 1)}
                              aria-label="Increase quantity"
                              className="rounded-lg p-1 text-stone-600 hover:bg-stone-100 disabled:opacity-40 dark:text-stone-300 dark:hover:bg-white/10"
                            >
                              <Plus className="h-3 w-3" />
                            </button>
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Host Preview & Confirmation-Gated Checkout */}
          {activeGroup.is_host && activeGroup.status === "OPEN" && activeGroup.items.length > 0 && (
            <div className="space-y-3 rounded-2xl border border-brand-200/80 bg-brand-50/50 p-4 dark:border-brand-500/25 dark:bg-brand-500/10">
              {!preview ? (
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="text-xs">
                    <div className="font-extrabold text-stone-900 dark:text-white">
                      Ready to place the group order?
                    </div>
                    <p className="text-stone-600 dark:text-stone-300">
                      Only the host can lock &amp; preview the group cart with a server-bound confirmation ID.
                    </p>
                  </div>
                  <Button
                    size="sm"
                    loading={previewing}
                    disabled={activeGroup.has_conflicts}
                    onClick={() => void handlePreview()}
                  >
                    Preview group order ({formatINR(activeGroup.subtotal)})
                  </Button>
                </div>
              ) : (
                <div className="space-y-3 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-extrabold text-brand-800 dark:text-brand-200">
                      Group Order Preview Ready · ID {preview.confirmation_id.slice(0, 10)}
                    </span>
                    <Badge tone="brand">
                      <Clock className="h-3 w-3" /> ~{preview.eta_minutes} min ETA
                    </Badge>
                  </div>
                  <p className="text-stone-700 dark:text-stone-200">
                    {preview.member_count} participants · Total payable{" "}
                    <strong>{formatINR(preview.total_amount)}</strong> · Delivering to{" "}
                    <strong>{preview.delivery_address}</strong>.
                  </p>
                  {preview.requires_high_value_confirm && (
                    <label className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-2.5 text-red-900 dark:border-red-500/30 dark:bg-red-500/15 dark:text-red-200">
                      <input
                        type="checkbox"
                        checked={highValueAck}
                        onChange={(e) => setHighValueAck(e.target.checked)}
                        className="mt-0.5"
                      />
                      <span className="font-semibold">
                        <ShieldAlert className="mr-1 inline h-3.5 w-3.5" />
                        {preview.high_value_warning ??
                          `Confirm high-value group order above ₹2,000 (${formatINR(preview.total_amount)}).`}
                      </span>
                    </label>
                  )}
                  <div className="flex flex-wrap items-center gap-2">
                    <Button
                      size="sm"
                      loading={placing}
                      disabled={preview.requires_high_value_confirm && !highValueAck}
                      leftIcon={<CheckCircle2 className="h-4 w-4" />}
                      onClick={() => void handlePlace()}
                    >
                      Confirm &amp; place group order
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => setPreview(null)}>
                      Back to edit
                    </Button>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Placed Real Order Tracking */}
          {activeGroup.status === "PLACED" && activeGroup.placed_order && (
            <div className="space-y-2">
              <h3 className="text-sm font-extrabold text-emerald-700 dark:text-emerald-300">
                Group order placed! Live delivery status
              </h3>
              {activeGroup.is_host ? (
                <OrderTimelineCard
                  order={activeGroup.placed_order}
                  compact
                  onCancel={onCancelPlacedOrder}
                  onLiveUpdate={onOrderPlaced}
                />
              ) : (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-emerald-200 bg-emerald-50/70 p-4 text-xs text-emerald-900 dark:border-emerald-500/25 dark:bg-emerald-500/10 dark:text-emerald-200">
                  <span>
                    Host <strong>{activeGroup.host_name}</strong> placed Order{" "}
                    <code className="font-mono font-bold">{activeGroup.placed_order.id}</code> (
                    {formatINR(activeGroup.placed_order.total_amount)} · ETA ~
                    {activeGroup.placed_order.eta_minutes}m).
                  </span>
                  <Badge
                    tone={
                      activeGroup.placed_order.status === "CANCELLED"
                        ? "danger"
                        : activeGroup.placed_order.status === "DELIVERED"
                          ? "success"
                          : "brand"
                    }
                  >
                    {STATUS_LABELS[activeGroup.placed_order.status] ?? activeGroup.placed_order.status}
                  </Badge>
                </div>
              )}
            </div>
          )}

          {activeGroup.status === "CANCELLED" && (
            <div className="flex items-center gap-2 rounded-2xl border border-red-200 bg-red-50/80 px-4 py-3 text-xs font-semibold text-red-700 dark:border-red-500/25 dark:bg-red-500/10 dark:text-red-300">
              <XCircle className="h-4 w-4" /> This group order was cancelled by the host.
            </div>
          )}

          {/* Safe Group Menu Browser */}
          {activeGroup.status === "OPEN" && activeGroup.is_member && (
            <div className="space-y-3 border-t border-stone-100 pt-4 dark:border-white/[0.06]">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-extrabold text-stone-900 dark:text-white">
                  Add dishes from {activeGroup.restaurant_name}
                </h3>
                <input
                  type="search"
                  value={menuSearch}
                  onChange={(e) => setMenuSearch(e.target.value)}
                  placeholder="Filter dishes…"
                  className="rounded-xl border border-stone-200 bg-stone-50 px-3 py-1.5 text-xs text-stone-900 placeholder:text-stone-400 focus:border-brand-400 focus:outline-none dark:border-white/10 dark:bg-white/[0.04] dark:text-white"
                />
              </div>

              {menuLoading ? (
                <div className="flex items-center justify-center gap-2 py-6 text-xs text-stone-500">
                  <Loader2 className="h-4 w-4 animate-spin text-brand-500" /> Loading restaurant menu…
                </div>
              ) : (
                <div className="grid gap-2.5 sm:grid-cols-2">
                  {filteredMenuDishes.map(({ dish, safety }) => (
                    <div
                      key={dish.id}
                      className={cn(
                        "flex items-center justify-between gap-2.5 rounded-2xl border p-3 text-xs transition",
                        safety.ok
                          ? "border-stone-200/80 bg-white dark:border-white/10 dark:bg-white/[0.03]"
                          : "border-stone-200/60 bg-stone-50/70 opacity-65 dark:border-white/[0.06] dark:bg-white/[0.01]"
                      )}
                    >
                      <DishImage
                        src={dish.image_url}
                        alt={dish.name}
                        cuisine={activeGroup.restaurant_cuisine}
                        className={cn(
                          "h-13 w-14 shrink-0 rounded-xl ring-1 ring-stone-200/70 dark:ring-white/10",
                          !safety.ok && "grayscale-[45%]"
                        )}
                        emojiClassName="text-lg"
                      />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-1.5">
                          <VegMark type={dish.veg_type} className="h-3.5 w-3.5 shrink-0 [&>span]:h-1.5 [&>span]:w-1.5" />
                          <span className="truncate font-bold text-stone-900 dark:text-white">
                            {dish.name}
                          </span>
                        </div>
                        <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] text-stone-500 dark:text-stone-400">
                          <span className="font-bold text-stone-800 dark:text-stone-200">
                            {formatINR(dish.price)}
                          </span>
                          <span>· Spice {dish.spice_level}/5</span>
                          {dish.jain_friendly && <Badge tone="success" size="sm">Jain</Badge>}
                        </div>
                        {!safety.ok && safety.reason && (
                          <div className="mt-1 text-[10.5px] font-semibold text-red-600 dark:text-red-400">
                            Blocked: {safety.reason}
                          </div>
                        )}
                      </div>

                      <Button
                        size="xs"
                        variant={safety.ok ? "primary" : "outline"}
                        disabled={!safety.ok || busyKey === dish.id}
                        loading={busyKey === dish.id}
                        onClick={() => void handleAddItem(dish)}
                      >
                        {safety.ok ? "Add" : "Blocked"}
                      </Button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
