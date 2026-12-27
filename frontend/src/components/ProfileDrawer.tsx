import { useEffect, useState, type FormEvent } from "react";
import {
  Check,
  ChevronDown,
  Clock,
  Copy,
  Eye,
  EyeOff,
  Flame,
  HeartPulse,
  IndianRupee,
  LogOut,
  MapPin,
  Plug,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  User,
  Utensils,
  Wand2,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { extractProfileFromText } from "../lib/api";
import { cn } from "../lib/cn";
import { CITIES, type DietType, type SpicePreference } from "../lib/types";
import {
  AllergenPicker,
  CuisinePicker,
  DietPicker,
  HealthConditionPicker,
  SpicePicker,
  TagListInput,
} from "../profile/Pickers";
import { Button } from "./ui/Button";
import { FormSection, Input, Label, Select, Textarea } from "./ui/Field";
import { Avatar } from "./ui/Food";
import { CloseButton, Drawer } from "./ui/Modal";

interface ProfileDrawerProps {
  isOpen: boolean;
  onClose: () => void;
}

type McpClientTab = "claude" | "cursor" | "claude-code";

const ETA_OPTIONS: Array<{ label: string; value: number | null }> = [
  { label: "Any", value: null },
  { label: "≤25m", value: 25 },
  { label: "≤30m", value: 30 },
  { label: "≤45m", value: 45 },
];

export function ProfileDrawer({ isOpen, onClose }: ProfileDrawerProps) {
  const { user, token, updateProfile, logout } = useAuth();
  const toast = useToast();

  const [name, setName] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [address, setAddress] = useState("");
  const [diet, setDiet] = useState<DietType>("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [customAllergens, setCustomAllergens] = useState<string[]>([]);
  const [healthConditions, setHealthConditions] = useState<string[]>([]);
  const [favoriteCuisines, setFavoriteCuisines] = useState<string[]>([]);
  const [spicePreference, setSpicePreference] = useState<SpicePreference | null>(null);
  const [dislikedIngredients, setDislikedIngredients] = useState<string[]>([]);
  const [defaultBudget, setDefaultBudget] = useState<number>(500);
  const [preferredMaxEta, setPreferredMaxEta] = useState<number | null>(null);
  const [dietaryNotes, setDietaryNotes] = useState("");

  // Optional inline Gemini AI quick-update box
  const [aiOpen, setAiOpen] = useState(false);
  const [aiText, setAiText] = useState("");
  const [aiLoading, setAiLoading] = useState(false);

  // Connect Claude & Cursor (MCP) helper
  const [mcpOpen, setMcpOpen] = useState(false);
  const [mcpTab, setMcpTab] = useState<McpClientTab>("claude");
  const [showMcpToken, setShowMcpToken] = useState(false);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (user && isOpen) {
      setName(user.name);
      setCity(user.city);
      setAddress(user.address);
      setDiet(user.diet);
      setAllergens(user.allergens);
      setCustomAllergens(user.custom_allergens ?? []);
      setHealthConditions(user.health_conditions ?? []);
      setFavoriteCuisines(user.favorite_cuisines ?? []);
      setSpicePreference(user.spice_preference ?? null);
      setDislikedIngredients(user.disliked_ingredients ?? []);
      setDefaultBudget(user.default_budget);
      setPreferredMaxEta(user.preferred_max_eta_minutes ?? null);
      setDietaryNotes(user.dietary_notes ?? "");
      setAiOpen(false);
      setAiText("");
      setError(null);
    }
  }, [user, isOpen]);

  if (!user) return null;

  const autoLinkAllergen = (allergen: string) => {
    setAllergens((prev) => (prev.includes(allergen) ? prev : [...prev, allergen]));
  };

  const handleAiApply = async () => {
    if (!token || aiText.trim().length < 5) return;
    setAiLoading(true);
    setError(null);
    try {
      const parsed = await extractProfileFromText(token, aiText.trim());
      if (parsed.city) setCity(parsed.city);
      if (parsed.diet) setDiet(parsed.diet);
      if (parsed.allergens.length > 0) {
        setAllergens((prev) => Array.from(new Set([...prev, ...parsed.allergens])));
      }
      if (parsed.custom_allergens.length > 0) {
        setCustomAllergens((prev) => Array.from(new Set([...prev, ...parsed.custom_allergens])));
      }
      if (parsed.health_conditions.length > 0) {
        setHealthConditions((prev) => Array.from(new Set([...prev, ...parsed.health_conditions])));
      }
      if (parsed.favorite_cuisines.length > 0) {
        setFavoriteCuisines((prev) => Array.from(new Set([...prev, ...parsed.favorite_cuisines])));
      }
      if (parsed.spice_preference) setSpicePreference(parsed.spice_preference);
      if (parsed.disliked_ingredients.length > 0) {
        setDislikedIngredients((prev) =>
          Array.from(new Set([...prev, ...parsed.disliked_ingredients]))
        );
      }
      if (parsed.default_budget !== null) setDefaultBudget(parsed.default_budget);
      if (parsed.preferred_max_eta_minutes !== null) {
        setPreferredMaxEta(parsed.preferred_max_eta_minutes);
      }
      if (parsed.address) setAddress(parsed.address);
      if (parsed.dietary_notes) setDietaryNotes(parsed.dietary_notes);

      toast.success("Fields updated from Gemini AI", {
        description: "Review your changes below and tap Save.",
      });
      setAiOpen(false);
      setAiText("");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not extract preferences");
    } finally {
      setAiLoading(false);
    }
  };

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await updateProfile({
        name: name.trim() || user.name,
        city,
        address: address.trim() || user.address,
        diet,
        allergens,
        custom_allergens: customAllergens,
        health_conditions: healthConditions,
        favorite_cuisines: favoriteCuisines,
        spice_preference: spicePreference,
        clear_spice_preference: spicePreference === null,
        disliked_ingredients: dislikedIngredients,
        default_budget: Number(defaultBudget) || 500,
        preferred_max_eta_minutes: preferredMaxEta,
        clear_preferred_max_eta: preferredMaxEta === null,
        dietary_notes: dietaryNotes.trim(),
      });
      toast.success("Profile & guardrails saved", {
        description: "Catalog filters, Genie prompt & cart checks updated immediately.",
      });
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not save profile");
    } finally {
      setSaving(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    toast.info("Signed out");
    onClose();
  };

  const mcpUrl = `${window.location.origin}/mcp`;
  const maskedToken = token ? `${token.slice(0, 6)}••••••••${token.slice(-4)}` : "<bearer_token>";
  const displayToken = showMcpToken && token ? token : maskedToken;
  const copyableToken = token || "<bearer_token>";

  const buildMcpSnippet = (client: McpClientTab, bearer: string) => {
    if (client === "cursor") {
      return JSON.stringify(
        {
          mcpServers: {
            "twiggy-genie": {
              url: mcpUrl,
              headers: { Authorization: `Bearer ${bearer}` },
            },
          },
        },
        null,
        2
      );
    }
    if (client === "claude-code") {
      return `claude mcp add --transport http twiggy-genie ${mcpUrl} --header "Authorization: Bearer ${bearer}"`;
    }
    return JSON.stringify(
      {
        mcpServers: {
          "twiggy-genie": {
            command: "npx",
            args: [
              "-y",
              "mcp-remote",
              mcpUrl,
              "--no-oauth",
              "--header",
              "Authorization:${AUTH_HEADER}",
            ],
            env: {
              AUTH_HEADER: `Bearer ${bearer}`,
            },
          },
        },
      },
      null,
      2
    );
  };

  const copyMcpText = async (key: string, text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      toast.success(`${label} copied`);
      window.setTimeout(() => setCopiedKey((prev) => (prev === key ? null : prev)), 1800);
    } catch {
      toast.error("Could not copy to clipboard");
    }
  };

  const providerLabel =
    user.auth_provider === "google"
      ? "Google verified"
      : user.auth_provider === "both"
        ? "Google + Email verified"
        : user.email_verified
          ? "Verified email"
          : "Code-enforced guardrails";

  return (
    <Drawer open={isOpen} onClose={onClose} labelledBy="profile-drawer-title" className="sm:max-w-lg">
      {/* Gradient header */}
      <div className="relative shrink-0 overflow-clip bg-brand-gradient px-6 pb-6 pt-6 text-white">
        <div className="pointer-events-none absolute -right-12 -top-12 h-40 w-40 rounded-full bg-white/15 blur-2xl" />
        <div className="relative flex items-center gap-4 pr-10">
          <Avatar
            name={user.name}
            src={user.avatar_url}
            size="lg"
            className="ring-4 ring-white/25 dark:ring-white/25"
          />
          <div className="min-w-0">
            <h2 id="profile-drawer-title" className="truncate text-xl font-extrabold">
              {user.name}
            </h2>
            <p className="truncate text-xs text-white/85">{user.email}</p>
            <span className="mt-2 inline-flex items-center gap-1 rounded-full bg-white/20 px-2.5 py-0.5 text-[10.5px] font-bold backdrop-blur">
              <ShieldCheck className="h-3 w-3" /> {providerLabel}
            </span>
          </div>
        </div>
        <CloseButton
          onClick={onClose}
          label="Close profile drawer"
          className="absolute right-3 top-3 z-10 bg-black/20 text-white hover:bg-black/35 hover:text-white dark:text-white dark:hover:bg-black/40 dark:hover:text-white"
        />
      </div>

      {/* Form body */}
      <form id="profile-form" onSubmit={handleSave} className="flex-1 space-y-6 overflow-y-auto p-6">
        {error && (
          <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-semibold text-red-800 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
            {error}
          </div>
        )}

        {/* Quick AI Update Bar */}
        <div className="rounded-2xl border border-brand-200/80 bg-brand-50/50 p-3.5 dark:border-brand-500/25 dark:bg-brand-500/10">
          <button
            type="button"
            onClick={() => setAiOpen((open) => !open)}
            className="flex w-full items-center justify-between text-left"
          >
            <span className="inline-flex items-center gap-2 text-xs font-bold text-brand-700 dark:text-brand-200">
              <Sparkles className="h-3.5 w-3.5" />
              Update profile with Gemini AI paragraph
            </span>
            <span className="text-[11px] font-semibold text-brand-600 dark:text-brand-300">
              {aiOpen ? "Hide" : "Open"}
            </span>
          </button>
          {aiOpen && (
            <div className="mt-3 space-y-2.5">
              <Textarea
                rows={2}
                value={aiText}
                onChange={(e) => setAiText(e.target.value)}
                placeholder="e.g. I moved to Hyderabad, avoiding dairy & mushrooms now, budget ₹600, love spicy Biryani"
                className="text-xs"
              />
              <Button
                type="button"
                size="sm"
                loading={aiLoading}
                disabled={aiText.trim().length < 5}
                onClick={() => void handleAiApply()}
                leftIcon={<Wand2 className="h-3.5 w-3.5" />}
              >
                Extract &amp; apply to fields
              </Button>
            </div>
          )}
        </div>

        <FormSection title="Personal" icon={<User className="h-3.5 w-3.5" />}>
          <div>
            <Label htmlFor="prof-name">Display name</Label>
            <Input
              id="prof-name"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              leftIcon={<User className="h-4 w-4" />}
            />
          </div>
        </FormSection>

        <FormSection title="Delivery & budget" icon={<MapPin className="h-3.5 w-3.5" />}>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label htmlFor="prof-city">City</Label>
              <Select id="prof-city" value={city} onChange={(e) => setCity(e.target.value)}>
                {CITIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label htmlFor="prof-budget">Default budget</Label>
              <Input
                id="prof-budget"
                type="number"
                min={50}
                max={50000}
                value={defaultBudget}
                onChange={(e) => setDefaultBudget(Number(e.target.value))}
                leftIcon={<IndianRupee className="h-4 w-4" />}
              />
            </div>
          </div>
          <div>
            <Label htmlFor="prof-address">Delivery address</Label>
            <Textarea
              id="prof-address"
              rows={2}
              required
              value={address}
              onChange={(e) => setAddress(e.target.value)}
            />
          </div>
          <div>
            <Label className="flex items-center gap-1.5">
              <Clock className="h-3.5 w-3.5 text-brand-500" /> Preferred max ETA
            </Label>
            <div className="grid grid-cols-4 gap-1.5">
              {ETA_OPTIONS.map((opt) => (
                <button
                  key={opt.label}
                  type="button"
                  onClick={() => setPreferredMaxEta(opt.value)}
                  className={cn(
                    "h-9 rounded-xl border text-xs font-bold transition",
                    preferredMaxEta === opt.value
                      ? "border-brand-400 bg-brand-50 text-brand-700 dark:border-brand-500/50 dark:bg-brand-500/15 dark:text-brand-200"
                      : "border-stone-200 bg-white text-stone-600 hover:border-stone-300 dark:border-white/10 dark:bg-white/[0.03] dark:text-stone-300"
                  )}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>
        </FormSection>

        <FormSection title="Dietary rule" icon={<ShieldCheck className="h-3.5 w-3.5" />}>
          <DietPicker value={diet} onChange={setDiet} />
        </FormSection>

        <FormSection title="Allergens & health" icon={<ShieldAlert className="h-3.5 w-3.5 text-red-500" />}>
          <div>
            <Label>Blocked catalog allergens</Label>
            <AllergenPicker value={allergens} onChange={setAllergens} />
          </div>
          <div>
            <Label>Custom allergens / strict dish-name avoids</Label>
            <TagListInput
              value={customAllergens}
              onChange={setCustomAllergens}
              placeholder="e.g. mushroom, sesame, mustard…"
              suggestions={["mushroom", "sesame", "mustard", "coconut"]}
              tone="danger"
            />
          </div>
          <div>
            <Label className="flex items-center gap-1.5">
              <HeartPulse className="h-3.5 w-3.5 text-violet-500" /> Health conditions &amp; goals
            </Label>
            <HealthConditionPicker
              compact
              value={healthConditions}
              onChange={setHealthConditions}
              onAutoLinkAllergen={autoLinkAllergen}
            />
          </div>
        </FormSection>

        <FormSection title="Taste & preferences" icon={<Utensils className="h-3.5 w-3.5" />}>
          <div>
            <Label>Favorite cuisines</Label>
            <CuisinePicker value={favoriteCuisines} onChange={setFavoriteCuisines} />
          </div>
          <div>
            <Label className="flex items-center gap-1.5">
              <Flame className="h-3.5 w-3.5 text-chili-500" /> Spice preference
            </Label>
            <SpicePicker value={spicePreference} onChange={setSpicePreference} />
          </div>
          <div>
            <Label>Disliked ingredients</Label>
            <TagListInput
              value={dislikedIngredients}
              onChange={setDislikedIngredients}
              placeholder="e.g. brinjal, karela, coriander…"
            />
          </div>
          <div>
            <Label htmlFor="prof-notes">Personal dietary notes</Label>
            <Textarea
              id="prof-notes"
              rows={2}
              maxLength={500}
              value={dietaryNotes}
              onChange={(e) => setDietaryNotes(e.target.value)}
              placeholder="Any extra food or health preferences for Genie…"
            />
          </div>
        </FormSection>

        {/* Connect Claude & Cursor via Remote MCP */}
        <div className="rounded-2xl border border-stone-200/80 bg-stone-50/70 dark:border-white/10 dark:bg-white/[0.03]">
          <button
            type="button"
            onClick={() => setMcpOpen((v) => !v)}
            className="flex w-full items-center justify-between gap-2 px-4 py-3 text-left"
          >
            <span className="flex items-center gap-2 text-xs font-extrabold uppercase tracking-wider text-stone-700 dark:text-stone-200">
              <Plug className="h-3.5 w-3.5 text-brand-500" />
              Connect Claude &amp; Cursor (MCP)
            </span>
            <ChevronDown
              className={`h-4 w-4 text-stone-400 transition-transform ${mcpOpen ? "rotate-180" : ""}`}
            />
          </button>

          {mcpOpen && (
            <div className="space-y-3 border-t border-stone-200/70 px-4 pb-4 pt-3 text-xs dark:border-white/10">
              <p className="leading-relaxed text-stone-600 dark:text-stone-300">
                Paste this URL directly into <strong>Claude (Settings → Connectors)</strong> or{" "}
                <strong>Cursor</strong> for 1-click OAuth 2.1 sign-in, or copy a static Bearer config below.
              </p>

              <div className="flex items-center gap-1.5 rounded-xl border border-stone-200/80 bg-white px-2.5 py-2 dark:border-white/10 dark:bg-night-800">
                <code className="min-w-0 flex-1 truncate font-mono text-[11px] text-stone-800 dark:text-stone-200">
                  {mcpUrl}
                </code>
                <button
                  type="button"
                  onClick={() => void copyMcpText("url", mcpUrl, "MCP endpoint URL")}
                  className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-brand-50 px-2 py-1 text-[11px] font-bold text-brand-700 transition hover:bg-brand-100 dark:bg-brand-500/15 dark:text-brand-300"
                >
                  {copiedKey === "url" ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
                  {copiedKey === "url" ? "Copied" : "Copy URL"}
                </button>
              </div>

              <div className="flex items-center justify-between gap-2">
                <div className="inline-flex rounded-xl bg-stone-200/70 p-0.5 dark:bg-white/[0.06]">
                  {(
                    [
                      { id: "claude", label: "Claude Desktop" },
                      { id: "cursor", label: "Cursor" },
                      { id: "claude-code", label: "Claude Code" },
                    ] as const
                  ).map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setMcpTab(item.id)}
                      className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold transition ${
                        mcpTab === item.id
                          ? "bg-white text-stone-900 shadow-2xs dark:bg-white/15 dark:text-white"
                          : "text-stone-500 hover:text-stone-800 dark:text-stone-400"
                      }`}
                    >
                      {item.label}
                    </button>
                  ))}
                </div>
                <button
                  type="button"
                  onClick={() => setShowMcpToken((v) => !v)}
                  className="inline-flex items-center gap-1 text-[11px] font-semibold text-stone-500 hover:text-stone-800 dark:text-stone-400 dark:hover:text-stone-200"
                >
                  {showMcpToken ? <EyeOff className="h-3 w-3" /> : <Eye className="h-3 w-3" />}
                  {showMcpToken ? "Mask" : "Reveal"}
                </button>
              </div>

              <div className="relative overflow-hidden rounded-xl border border-stone-200/80 bg-stone-950 p-3 text-stone-100 dark:border-white/10">
                <pre className="max-h-44 overflow-auto font-mono text-[10.5px] leading-relaxed">
                  {buildMcpSnippet(mcpTab, displayToken)}
                </pre>
                <button
                  type="button"
                  onClick={() =>
                    void copyMcpText(
                      `snippet-${mcpTab}`,
                      buildMcpSnippet(mcpTab, copyableToken),
                      `${mcpTab === "cursor" ? "Cursor" : mcpTab === "claude-code" ? "Claude Code" : "Claude Desktop"} config`
                    )
                  }
                  className="mt-2 inline-flex items-center gap-1 rounded-lg bg-white/10 px-2.5 py-1 text-[11px] font-bold text-white transition hover:bg-white/20"
                >
                  {copiedKey === `snippet-${mcpTab}` ? (
                    <Check className="h-3 w-3 text-emerald-400" />
                  ) : (
                    <Copy className="h-3 w-3" />
                  )}
                  {copiedKey === `snippet-${mcpTab}` ? "Copied config" : "Copy config"}
                </button>
              </div>
            </div>
          )}
        </div>
      </form>

      {/* Sticky footer */}
      <div className="shrink-0 space-y-2.5 border-t border-stone-200/80 bg-stone-50/70 p-4 dark:border-white/10 dark:bg-night-800">
        <Button
          type="submit"
          form="profile-form"
          fullWidth
          loading={saving}
          leftIcon={<Check className="h-4 w-4" />}
        >
          Save profile changes
        </Button>
        <Button
          variant="outline"
          size="sm"
          fullWidth
          onClick={() => void handleLogout()}
          leftIcon={<LogOut className="h-4 w-4" />}
        >
          Sign out
        </Button>
      </div>
    </Drawer>
  );
}
