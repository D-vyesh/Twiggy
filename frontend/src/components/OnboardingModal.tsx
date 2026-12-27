import { useState, type FormEvent } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Check,
  CheckCircle2,
  ClipboardList,
  Clock,
  Flame,
  HeartPulse,
  IndianRupee,
  LogOut,
  MapPin,
  Mic,
  MicOff,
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
import {
  CITIES,
  type DietType,
  type ProfileExtractResult,
  type SpicePreference,
} from "../lib/types";
import { useVoice } from "../lib/useVoice";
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
import { Avatar, Logo } from "./ui/Food";
import { ThemeToggle } from "./ui/ThemeToggle";

type OnboardingPipeline = "ai" | "manual";

const AI_EXAMPLES = [
  {
    label: "Veg + Peanuts + Diabetes",
    text: "I live in Bengaluru near Indiranagar, I'm pure vegetarian, allergic to peanuts and mushrooms, and diabetic so please avoid sugary desserts. I love mild South Indian and Healthy bowls under ₹400 delivered within 30 mins.",
  },
  {
    label: "Fitness High-Protein",
    text: "I'm in Mumbai (Bandra), non-veg, lactose intolerant so strictly no dairy or paneer. Focusing on high protein gym meals and spicy Biryani or Healthy bowls around ₹600.",
  },
  {
    label: "Jain + Hinglish",
    text: "Main Pune mein rehta hoon, Jain khana khata hoon, acidity ka issue hai isliye kam teekha chahiye, tree nuts se allergy hai aur budget ₹350 tak rakho.",
  },
];

const BUDGET_PRESETS = [250, 400, 500, 800, 1200];
const ETA_PRESETS: Array<{ label: string; value: number | null }> = [
  { label: "Any time", value: null },
  { label: "≤ 25 min", value: 25 },
  { label: "≤ 30 min", value: 30 },
  { label: "≤ 45 min", value: 45 },
];

export function OnboardingModal() {
  const { user, token, completeOnboarding, logout } = useAuth();
  const toast = useToast();

  const [pipeline, setPipeline] = useState<OnboardingPipeline>("ai");

  // AI Pipeline state
  const [paragraph, setParagraph] = useState("");
  const [extracting, setExtracting] = useState(false);
  const [extractResult, setExtractResult] = useState<ProfileExtractResult | null>(null);
  const [extractError, setExtractError] = useState<string | null>(null);

  // Unified editable profile draft (populated by Gemini AI OR manual inputs)
  const [name, setName] = useState(user?.name ?? "");
  const [city, setCity] = useState<string | null>(null);
  const [diet, setDiet] = useState<DietType | null>(null);
  const [allergens, setAllergens] = useState<string[]>([]);
  const [customAllergens, setCustomAllergens] = useState<string[]>([]);
  const [healthConditions, setHealthConditions] = useState<string[]>([]);
  const [favoriteCuisines, setFavoriteCuisines] = useState<string[]>([]);
  const [spicePreference, setSpicePreference] = useState<SpicePreference | null>(null);
  const [dislikedIngredients, setDislikedIngredients] = useState<string[]>([]);
  const [defaultBudget, setDefaultBudget] = useState<number>(500);
  const [preferredMaxEta, setPreferredMaxEta] = useState<number | null>(null);
  const [address, setAddress] = useState("");
  const [dietaryNotes, setDietaryNotes] = useState("");

  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  const voice = useVoice({
    onFinalTranscript: (transcript) => {
      setParagraph((prev) => (prev.trim() ? `${prev.trim()} ${transcript}` : transcript));
    },
  });

  if (!user) return null;

  const autoLinkAllergen = (allergen: string) => {
    setAllergens((prev) => (prev.includes(allergen) ? prev : [...prev, allergen]));
  };

  const applyExtractionToDraft = (res: ProfileExtractResult) => {
    if (res.city) setCity(res.city);
    if (res.diet) setDiet(res.diet);
    setAllergens(res.allergens);
    setCustomAllergens(res.custom_allergens);
    setHealthConditions(res.health_conditions);
    setFavoriteCuisines(res.favorite_cuisines);
    setSpicePreference(res.spice_preference);
    setDislikedIngredients(res.disliked_ingredients);
    if (res.default_budget !== null) setDefaultBudget(res.default_budget);
    setPreferredMaxEta(res.preferred_max_eta_minutes);
    if (res.address) setAddress(res.address);
    setDietaryNotes(res.dietary_notes);
  };

  const handleAnalyzeWithGemini = async () => {
    if (!token) return;
    if (paragraph.trim().length < 5) {
      setExtractError("Write at least a short sentence about your city, diet, allergies, or food preferences.");
      return;
    }
    setExtractError(null);
    setSaveError(null);
    setExtracting(true);
    try {
      const parsed = await extractProfileFromText(token, paragraph.trim());
      setExtractResult(parsed);
      applyExtractionToDraft(parsed);
      if (parsed.missing_required.length === 0) {
        toast.success("Profile analyzed by Gemini AI!", {
          description: "Review your detected guardrails below and save.",
        });
      } else {
        toast.info("Almost done — confirm required fields", {
          description: `Please select your ${parsed.missing_required.join(" and ")} below.`,
        });
      }
    } catch (err: unknown) {
      setExtractError(err instanceof Error ? err.message : "Could not analyze text right now.");
    } finally {
      setExtracting(false);
    }
  };

  const canSave = Boolean(city && diet);

  const handleComplete = async (e?: FormEvent) => {
    e?.preventDefault();
    if (!city || !diet) {
      setSaveError("Please select both your City and Dietary Preference before continuing.");
      return;
    }
    setSaveError(null);
    setSaving(true);
    try {
      await completeOnboarding({
        name: name.trim() || user.name,
        city,
        diet,
        allergens,
        custom_allergens: customAllergens,
        health_conditions: healthConditions,
        favorite_cuisines: favoriteCuisines,
        spice_preference: spicePreference,
        disliked_ingredients: dislikedIngredients,
        default_budget: Number(defaultBudget) || 500,
        preferred_max_eta_minutes: preferredMaxEta,
        address: address.trim() || undefined,
        dietary_notes: dietaryNotes.trim(),
        onboarding_mode: pipeline,
      });
      toast.success("You're all set!", {
        description: "Your code-enforced food & health guardrails are now active.",
      });
    } catch (err: unknown) {
      setSaveError(err instanceof Error ? err.message : "Could not save profile.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="relative min-h-screen overflow-x-hidden bg-cream pb-16 dark:bg-night">
      {/* Ambient background matching Landing */}
      <div className="pointer-events-none fixed inset-x-0 top-0 -z-10 h-[520px] overflow-hidden">
        <div className="absolute -left-24 -top-36 h-[420px] w-[420px] rounded-full bg-brand-300/30 blur-[110px] dark:bg-brand-600/15" />
        <div className="absolute right-0 top-10 h-[360px] w-[360px] rounded-full bg-rose-300/25 blur-[110px] dark:bg-chili-600/15" />
      </div>

      {/* Top bar */}
      <header className="sticky top-0 z-30 border-b border-stone-200/70 bg-cream/85 backdrop-blur-xl dark:border-white/[0.06] dark:bg-night/85">
        <div className="mx-auto flex h-16 max-w-5xl items-center justify-between px-4 sm:px-6">
          <Logo size="sm" />
          <div className="flex items-center gap-3">
            <div className="hidden items-center gap-2 sm:flex">
              <Avatar name={user.name} src={user.avatar_url} size="sm" />
              <div className="text-left leading-tight">
                <p className="text-xs font-bold text-stone-900 dark:text-white">{user.name}</p>
                <p className="text-[11px] text-stone-500 dark:text-stone-400">{user.email}</p>
              </div>
            </div>
            <ThemeToggle />
            <Button
              variant="ghost"
              size="sm"
              onClick={() => void logout()}
              leftIcon={<LogOut className="h-3.5 w-3.5" />}
            >
              Sign out
            </Button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-4xl px-4 pt-8 sm:px-6">
        {/* Welcome banner */}
        <div className="text-center">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-bold text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/15 dark:text-emerald-300">
            <CheckCircle2 className="h-3.5 w-3.5" />{" "}
            {user.auth_provider === "both"
              ? "Google + Email verified"
              : user.auth_provider === "google"
                ? "Google verified"
                : "Email verified"}{" "}
            — 1 quick step left
          </span>
          <h1 className="mt-3 text-3xl font-extrabold tracking-tight text-stone-900 sm:text-4xl dark:text-white">
            Personalize your food &amp; safety profile
          </h1>
          <p className="mx-auto mt-2 max-w-2xl text-sm text-stone-600 dark:text-stone-300">
            Tell Twiggy Genie your city, dietary rule, allergies, health conditions, and budget.
            Only <strong className="text-stone-900 dark:text-white">City</strong> and{" "}
            <strong className="text-stone-900 dark:text-white">Veg / Diet</strong> are required — pick
            whichever setup style you prefer.
          </p>
        </div>

        {/* Dual-Pipeline Selector Cards */}
        <div className="mt-7 grid gap-3 sm:grid-cols-2" role="tablist" aria-label="Onboarding setup pipeline">
          <button
            type="button"
            role="tab"
            aria-selected={pipeline === "ai"}
            onClick={() => {
              setPipeline("ai");
              setSaveError(null);
            }}
            className={cn(
              "relative flex items-start gap-3.5 rounded-3xl border p-4 text-left transition-all",
              pipeline === "ai"
                ? "border-brand-400 bg-white shadow-[0_12px_32px_-16px_rgba(249,115,22,0.55)] ring-2 ring-brand-500/20 dark:border-brand-500/60 dark:bg-night-800"
                : "border-stone-200/80 bg-white/60 hover:border-stone-300 hover:bg-white dark:border-white/10 dark:bg-white/[0.03] dark:hover:bg-white/[0.06]"
            )}
          >
            <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-brand-gradient text-white shadow-sm">
              <Sparkles className="h-5 w-5" />
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2">
                <span className="text-sm font-extrabold text-stone-900 dark:text-white">
                  Describe in One Box
                </span>
                <span className="rounded-full bg-brand-100 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-brand-700 dark:bg-brand-500/20 dark:text-brand-200">
                  Gemini AI
                </span>
              </div>
              <p className="mt-1 text-xs leading-relaxed text-stone-500 dark:text-stone-400">
                Write everything in one natural paragraph (English or Hinglish) — allergies, health
                needs, budget &amp; cravings. Gemini auto-configures your profile.
              </p>
            </div>
          </button>

          <button
            type="button"
            role="tab"
            aria-selected={pipeline === "manual"}
            onClick={() => {
              setPipeline("manual");
              setSaveError(null);
            }}
            className={cn(
              "relative flex items-start gap-3.5 rounded-3xl border p-4 text-left transition-all",
              pipeline === "manual"
                ? "border-brand-400 bg-white shadow-[0_12px_32px_-16px_rgba(249,115,22,0.55)] ring-2 ring-brand-500/20 dark:border-brand-500/60 dark:bg-night-800"
                : "border-stone-200/80 bg-white/60 hover:border-stone-300 hover:bg-white dark:border-white/10 dark:bg-white/[0.03] dark:hover:bg-white/[0.06]"
            )}
          >
            <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-stone-900 text-white shadow-sm dark:bg-white/15">
              <ClipboardList className="h-5 w-5" />
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2">
                <span className="text-sm font-extrabold text-stone-900 dark:text-white">
                  Fill Structured Form
                </span>
                <span className="rounded-full bg-stone-100 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-stone-600 dark:bg-white/10 dark:text-stone-300">
                  Manual
                </span>
              </div>
              <p className="mt-1 text-xs leading-relaxed text-stone-500 dark:text-stone-400">
                Tap through organized chips for city, diet, allergens, health conditions, spice
                tolerance, cuisines, budget &amp; delivery time.
              </p>
            </div>
          </button>
        </div>

        {/* PIPELINE A: AI PARAGRAPH BOX */}
        {pipeline === "ai" && (
          <div className="mt-6 space-y-6">
            <section className="card p-6 sm:p-7">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-extrabold text-stone-900 dark:text-white">
                    Tell Genie about yourself in one paragraph
                  </h2>
                  <p className="text-xs text-stone-500 dark:text-stone-400">
                    Mention your city, veg/non-veg/Jain diet, allergies, health conditions (diabetes,
                    lactose intolerance, acidity, high BP), favorite cuisines, spice, and meal budget.
                  </p>
                </div>
                {voice.sttSupported && (
                  <button
                    type="button"
                    onClick={voice.toggleListening}
                    className={cn(
                      "inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-bold transition",
                      voice.listening
                        ? "border-red-300 bg-red-50 text-red-700 dark:border-red-500/40 dark:bg-red-500/15 dark:text-red-300"
                        : "border-stone-200 bg-white text-stone-600 hover:border-brand-300 hover:text-brand-600 dark:border-white/10 dark:bg-white/[0.04] dark:text-stone-300"
                    )}
                  >
                    {voice.listening ? <MicOff className="h-3.5 w-3.5" /> : <Mic className="h-3.5 w-3.5" />}
                    {voice.listening ? "Stop dictation" : "Dictate"}
                  </button>
                )}
              </div>

              <div className="mt-4">
                <Textarea
                  rows={4}
                  value={paragraph}
                  onChange={(e) => setParagraph(e.target.value)}
                  placeholder="Example: I live in Bengaluru near Indiranagar. I'm pure veg, allergic to peanuts and mushrooms, lactose intolerant, and have diabetes so low sugar please. I love mild South Indian and Healthy food, budget around ₹400, delivery under 30 mins."
                  className="text-sm leading-relaxed"
                />
                {voice.interimTranscript && (
                  <p className="mt-1.5 text-xs italic text-brand-600 dark:text-brand-300">
                    Listening: &ldquo;{voice.interimTranscript}&rdquo;
                  </p>
                )}
              </div>

              {/* Example quick fills */}
              <div className="mt-3 flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] font-semibold text-stone-400">Try an example:</span>
                {AI_EXAMPLES.map((ex) => (
                  <button
                    key={ex.label}
                    type="button"
                    onClick={() => {
                      setParagraph(ex.text);
                      setExtractError(null);
                    }}
                    className="rounded-full border border-stone-200 bg-stone-50 px-2.5 py-1 text-[11px] font-semibold text-stone-600 transition hover:border-brand-300 hover:bg-brand-50 hover:text-brand-700 dark:border-white/10 dark:bg-white/[0.04] dark:text-stone-300 dark:hover:border-brand-500/40"
                  >
                    {ex.label}
                  </button>
                ))}
              </div>

              {extractError && (
                <div className="mt-4 rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-semibold text-red-800 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
                  {extractError}
                </div>
              )}

              <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
                <p className="text-[11.5px] text-stone-500 dark:text-stone-400">
                  You&apos;ll always review and approve every extracted allergy &amp; diet rule before saving.
                </p>
                <Button
                  type="button"
                  size="lg"
                  loading={extracting}
                  onClick={() => void handleAnalyzeWithGemini()}
                  leftIcon={<Wand2 className="h-4 w-4" />}
                >
                  {extractResult ? "Re-analyze with Gemini AI" : "Analyze with Gemini AI"}
                </Button>
              </div>
            </section>

            {/* Editable AI Review Card (shown after extraction) */}
            {extractResult && (
              <section className="card animate-slide-up space-y-6 border-brand-200/80 p-6 sm:p-7 dark:border-brand-500/25">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-bold text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300">
                        <Sparkles className="h-3 w-3" />
                        {extractResult.extraction_source === "gemini"
                          ? "Extracted by Gemini AI"
                          : "Smart rule-based extraction"}
                      </span>
                      {!canSave && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2.5 py-0.5 text-[11px] font-bold text-amber-800 dark:bg-amber-500/20 dark:text-amber-200">
                          <AlertTriangle className="h-3 w-3" /> Confirm required fields
                        </span>
                      )}
                    </div>
                    <h3 className="mt-2 text-lg font-extrabold text-stone-900 dark:text-white">
                      Review &amp; confirm your safety profile
                    </h3>
                  </div>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setPipeline("manual")}
                    leftIcon={<ClipboardList className="h-3.5 w-3.5" />}
                  >
                    Fine-tune in Manual Form
                  </Button>
                </div>

                {extractResult.unsupported_city_mentioned && !city && (
                  <div className="flex items-start gap-2.5 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-medium text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/15 dark:text-amber-200">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                    <span>
                      Twiggy currently delivers in Bengaluru, Mumbai, Delhi, Hyderabad, Pune &amp;
                      Chennai (we noticed &ldquo;{extractResult.unsupported_city_mentioned}&rdquo;).
                      Please choose one of our 6 cities below.
                    </span>
                  </div>
                )}

                {extractResult.inferred_notes.length > 0 && (
                  <div className="rounded-2xl bg-stone-50 px-4 py-3 text-xs text-stone-600 dark:bg-white/[0.04] dark:text-stone-300">
                    <p className="mb-1.5 text-[11px] font-bold uppercase tracking-wider text-stone-400">
                      What Genie understood
                    </p>
                    <ul className="space-y-1">
                      {extractResult.inferred_notes.map((note) => (
                        <li key={note} className="flex items-start gap-1.5">
                          <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-500" />
                          <span>{note}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* Required City & Diet with visual confirmation */}
                <div className="grid gap-4 sm:grid-cols-2">
                  <div
                    className={cn(
                      "rounded-2xl border p-4",
                      city
                        ? "border-emerald-200/80 bg-emerald-50/30 dark:border-emerald-500/25 dark:bg-emerald-500/[0.06]"
                        : "border-amber-300 bg-amber-50/50 dark:border-amber-500/40 dark:bg-amber-500/10"
                    )}
                  >
                    <div className="mb-2 flex items-center justify-between">
                      <Label htmlFor="ai-city" className="mb-0">
                        City <span className="text-red-500">*</span>
                      </Label>
                      <span
                        className={cn(
                          "text-[10.5px] font-bold uppercase",
                          city ? "text-emerald-600 dark:text-emerald-400" : "text-amber-700 dark:text-amber-300"
                        )}
                      >
                        {city ? "✓ Confirmed" : "Required"}
                      </span>
                    </div>
                    <Select
                      id="ai-city"
                      value={city ?? ""}
                      onChange={(e) => setCity(e.target.value || null)}
                    >
                      <option value="">Select your city…</option>
                      {CITIES.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </Select>
                  </div>

                  <div
                    className={cn(
                      "rounded-2xl border p-4",
                      diet
                        ? "border-emerald-200/80 bg-emerald-50/30 dark:border-emerald-500/25 dark:bg-emerald-500/[0.06]"
                        : "border-amber-300 bg-amber-50/50 dark:border-amber-500/40 dark:bg-amber-500/10"
                    )}
                  >
                    <div className="mb-2 flex items-center justify-between">
                      <Label className="mb-0">
                        Diet guardrail <span className="text-red-500">*</span>
                      </Label>
                      <span
                        className={cn(
                          "text-[10.5px] font-bold uppercase",
                          diet ? "text-emerald-600 dark:text-emerald-400" : "text-amber-700 dark:text-amber-300"
                        )}
                      >
                        {diet ? "✓ Confirmed" : "Required"}
                      </span>
                    </div>
                    <DietPicker value={diet} onChange={setDiet} />
                  </div>
                </div>

                {/* Editable extracted guardrails & health controls */}
                <div className="space-y-5">
                  <div>
                    <Label>Hard-blocked catalog allergens (enforced in code)</Label>
                    <AllergenPicker value={allergens} onChange={setAllergens} />
                  </div>

                  <div>
                    <Label>Custom allergens / strict dish-name avoids</Label>
                    <TagListInput
                      value={customAllergens}
                      onChange={setCustomAllergens}
                      placeholder="Type & press Enter (e.g. mushroom, sesame, mustard)…"
                      suggestions={["mushroom", "sesame", "mustard", "coconut", "onion", "garlic"]}
                      tone="danger"
                    />
                  </div>

                  <div>
                    <Label>Health conditions &amp; wellness goals</Label>
                    <HealthConditionPicker
                      compact
                      value={healthConditions}
                      onChange={setHealthConditions}
                      onAutoLinkAllergen={autoLinkAllergen}
                    />
                  </div>

                  <div className="grid gap-4 sm:grid-cols-2">
                    <div>
                      <Label>Favorite cuisines</Label>
                      <CuisinePicker value={favoriteCuisines} onChange={setFavoriteCuisines} />
                    </div>
                    <div className="space-y-3">
                      <div>
                        <Label htmlFor="ai-budget">Default meal budget (₹)</Label>
                        <Input
                          id="ai-budget"
                          type="number"
                          min={50}
                          max={50000}
                          value={defaultBudget}
                          onChange={(e) => setDefaultBudget(Number(e.target.value))}
                          leftIcon={<IndianRupee className="h-4 w-4" />}
                        />
                      </div>
                      <div>
                        <Label htmlFor="ai-address">Delivery address (optional)</Label>
                        <Input
                          id="ai-address"
                          value={address}
                          onChange={(e) => setAddress(e.target.value)}
                          placeholder={city ? `e.g. Central ${city}` : "Street / area"}
                          leftIcon={<MapPin className="h-4 w-4" />}
                        />
                      </div>
                    </div>
                  </div>

                  <div>
                    <Label>Spice preference</Label>
                    <SpicePicker value={spicePreference} onChange={setSpicePreference} />
                  </div>

                  {saveError && (
                    <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-semibold text-red-800 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
                      {saveError}
                    </div>
                  )}

                  <div className="flex flex-wrap items-center justify-end gap-3 border-t border-stone-200/80 pt-5 dark:border-white/10">
                    <Button
                      type="button"
                      size="lg"
                      loading={saving}
                      disabled={!canSave}
                      onClick={() => void handleComplete()}
                      rightIcon={<ArrowRight className="h-4 w-4" />}
                    >
                      Save profile &amp; start ordering
                    </Button>
                  </div>
                </div>
              </section>
            )}
          </div>
        )}

        {/* PIPELINE B: MANUAL STRUCTURED FORM */}
        {pipeline === "manual" && (
          <form onSubmit={handleComplete} className="card mt-6 space-y-7 p-6 sm:p-8">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-lg font-extrabold text-stone-900 dark:text-white">
                  Build your profile manually
                </h2>
                <p className="text-xs text-stone-500 dark:text-stone-400">
                  Fields marked <span className="font-bold text-red-500">*</span> are required.
                  Everything else helps Genie pick safer, tastier dishes from order #1.
                </p>
              </div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setPipeline("ai")}
                leftIcon={<Sparkles className="h-3.5 w-3.5" />}
              >
                Or describe with Gemini AI
              </Button>
            </div>

            {saveError && (
              <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-semibold text-red-800 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
                {saveError}
              </div>
            )}

            {/* 1. Required Basics */}
            <FormSection title="Required basics" icon={<User className="h-3.5 w-3.5 text-brand-500" />}>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <Label htmlFor="man-name">Display name</Label>
                  <Input
                    id="man-name"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Your name"
                    leftIcon={<User className="h-4 w-4" />}
                  />
                </div>
                <div>
                  <Label htmlFor="man-city">
                    Delivery city <span className="text-red-500">*</span>
                  </Label>
                  <Select
                    id="man-city"
                    required
                    value={city ?? ""}
                    onChange={(e) => setCity(e.target.value || null)}
                  >
                    <option value="">Choose your city…</option>
                    {CITIES.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </Select>
                </div>
              </div>
              <div>
                <Label>
                  Dietary preference (hard-enforced in code) <span className="text-red-500">*</span>
                </Label>
                <DietPicker value={diet} onChange={setDiet} />
              </div>
            </FormSection>

            {/* 2. Allergies & Health Issues */}
            <FormSection
              title="Allergies & health guardrails"
              icon={<ShieldAlert className="h-3.5 w-3.5 text-red-500" />}
            >
              <div>
                <Label>Blocked catalog allergens (hard-blocked before cart)</Label>
                <AllergenPicker value={allergens} onChange={setAllergens} />
              </div>
              <div>
                <Label>Other allergies or strict avoids (checked against dish names)</Label>
                <TagListInput
                  value={customAllergens}
                  onChange={setCustomAllergens}
                  placeholder="Type & press Enter (e.g. sesame, mushroom, mustard, onion)…"
                  suggestions={["mushroom", "sesame", "mustard", "coconut", "onion", "garlic"]}
                  tone="danger"
                />
              </div>
              <div>
                <Label className="flex items-center gap-1.5">
                  <HeartPulse className="h-3.5 w-3.5 text-violet-500" />
                  Health conditions &amp; wellness goals
                </Label>
                <HealthConditionPicker
                  value={healthConditions}
                  onChange={setHealthConditions}
                  onAutoLinkAllergen={autoLinkAllergen}
                />
              </div>
            </FormSection>

            {/* 3. Taste, Cuisines & Dislikes */}
            <FormSection title="Taste & cuisine preferences" icon={<Utensils className="h-3.5 w-3.5 text-brand-500" />}>
              <div>
                <Label>Favorite cuisines</Label>
                <CuisinePicker value={favoriteCuisines} onChange={setFavoriteCuisines} />
              </div>
              <div>
                <Label className="flex items-center gap-1.5">
                  <Flame className="h-3.5 w-3.5 text-chili-500" />
                  Preferred spice level
                </Label>
                <SpicePicker value={spicePreference} onChange={setSpicePreference} />
              </div>
              <div>
                <Label>Disliked ingredients (soft avoid, not an allergy)</Label>
                <TagListInput
                  value={dislikedIngredients}
                  onChange={setDislikedIngredients}
                  placeholder="Type & press Enter (e.g. brinjal, karela, coriander)…"
                  suggestions={["brinjal", "karela", "coriander", "capsicum", "broccoli", "raita"]}
                />
              </div>
            </FormSection>

            {/* 4. Budget, ETA & Address */}
            <FormSection title="Budget & delivery" icon={<MapPin className="h-3.5 w-3.5 text-brand-500" />}>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <Label htmlFor="man-budget">Default budget per meal (₹)</Label>
                  <Input
                    id="man-budget"
                    type="number"
                    min={50}
                    max={50000}
                    value={defaultBudget}
                    onChange={(e) => setDefaultBudget(Number(e.target.value))}
                    leftIcon={<IndianRupee className="h-4 w-4" />}
                  />
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {BUDGET_PRESETS.map((amt) => (
                      <button
                        key={amt}
                        type="button"
                        onClick={() => setDefaultBudget(amt)}
                        className={cn(
                          "rounded-full border px-2.5 py-0.5 text-[11px] font-bold transition",
                          defaultBudget === amt
                            ? "border-brand-400 bg-brand-50 text-brand-700 dark:border-brand-500/50 dark:bg-brand-500/15 dark:text-brand-200"
                            : "border-stone-200 text-stone-500 hover:border-stone-300 dark:border-white/10 dark:text-stone-400"
                        )}
                      >
                        ₹{amt}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <Label className="flex items-center gap-1.5">
                    <Clock className="h-3.5 w-3.5 text-brand-500" />
                    Preferred max delivery time
                  </Label>
                  <div className="grid grid-cols-2 gap-2">
                    {ETA_PRESETS.map((opt) => {
                      const active = preferredMaxEta === opt.value;
                      return (
                        <button
                          key={opt.label}
                          type="button"
                          onClick={() => setPreferredMaxEta(opt.value)}
                          className={cn(
                            "h-10 rounded-xl border text-xs font-bold transition",
                            active
                              ? "border-brand-400 bg-brand-50 text-brand-700 dark:border-brand-500/50 dark:bg-brand-500/15 dark:text-brand-200"
                              : "border-stone-200 bg-white text-stone-600 hover:border-stone-300 dark:border-white/10 dark:bg-white/[0.03] dark:text-stone-300"
                          )}
                        >
                          {opt.label}
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>

              <div>
                <Label htmlFor="man-address">
                  Delivery address <span className="font-normal text-stone-400">(optional — defaults to Central {city || "City"})</span>
                </Label>
                <Input
                  id="man-address"
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  placeholder="e.g. Flat 4B, 100 Feet Road, Indiranagar"
                  leftIcon={<MapPin className="h-4 w-4" />}
                />
              </div>

              <div>
                <Label htmlFor="man-notes">
                  Additional dietary or lifestyle notes <span className="font-normal text-stone-400">(optional)</span>
                </Label>
                <Textarea
                  id="man-notes"
                  rows={2}
                  maxLength={500}
                  value={dietaryNotes}
                  onChange={(e) => setDietaryNotes(e.target.value)}
                  placeholder="e.g. Prefer light homestyle meals on weekdays, no ice-cold drinks"
                />
              </div>
            </FormSection>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-stone-200/80 pt-5 dark:border-white/10">
              <span className="inline-flex items-center gap-1.5 text-xs font-medium text-stone-500 dark:text-stone-400">
                <ShieldCheck className="h-4 w-4 text-emerald-500" />
                {canSave
                  ? `Ready for ${city} · ${diet}`
                  : "Select your City and Diet above to finish"}
              </span>
              <Button
                type="submit"
                size="lg"
                loading={saving}
                disabled={!canSave}
                rightIcon={<ArrowRight className="h-4 w-4" />}
              >
                Save profile &amp; start ordering
              </Button>
            </div>
          </form>
        )}
      </main>
    </div>
  );
}
