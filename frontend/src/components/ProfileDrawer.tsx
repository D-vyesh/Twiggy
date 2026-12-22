import { useEffect, useState, type FormEvent } from "react";
import { Check, Loader2, LogOut, ShieldAlert, X } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import {
  ALLERGEN_OPTIONS,
  CITIES,
  DIET_OPTIONS,
  type DietType,
} from "../lib/types";

interface ProfileDrawerProps {
  isOpen: boolean;
  onClose: () => void;
}

export function ProfileDrawer({ isOpen, onClose }: ProfileDrawerProps) {
  const { user, updateProfile, logout } = useAuth();
  const [name, setName] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [address, setAddress] = useState("");
  const [diet, setDiet] = useState<DietType>("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [defaultBudget, setDefaultBudget] = useState<number>(500);

  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (user && isOpen) {
      setName(user.name);
      setCity(user.city);
      setAddress(user.address);
      setDiet(user.diet);
      setAllergens(user.allergens);
      setDefaultBudget(user.default_budget);
      setError(null);
      setSavedNotice(false);
    }
  }, [user, isOpen]);

  if (!isOpen || !user) return null;

  const toggleAllergen = (value: string) => {
    setAllergens((prev) =>
      prev.includes(value) ? prev.filter((item) => item !== value) : [...prev, value]
    );
  };

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setSavedNotice(false);
    try {
      await updateProfile({
        name: name.trim(),
        city,
        address: address.trim(),
        diet,
        allergens,
        default_budget: Number(defaultBudget) || 500,
      });
      setSavedNotice(true);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not save profile");
    } finally {
      setSaving(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-stone-900/40 backdrop-blur-xs">
      <div className="flex h-full w-full max-w-md flex-col bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-stone-200 px-5 py-4">
          <div>
            <h2 className="text-base font-bold text-stone-900">Your Profile &amp; Guardrails</h2>
            <p className="text-xs text-stone-500">{user.email}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-stone-400 hover:bg-stone-100 hover:text-stone-700"
            aria-label="Close profile drawer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSave} className="flex-1 space-y-4 overflow-y-auto p-5">
          {error && (
            <div className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
              {error}
            </div>
          )}
          {savedNotice && (
            <div className="flex items-center gap-1.5 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800">
              <Check className="h-4 w-4" />
              Profile saved. Guardrails updated immediately.
            </div>
          )}

          <div>
            <label className="block text-xs font-medium text-stone-700">Name</label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="mt-1 w-full rounded-xl border border-stone-300 px-3 py-2 text-sm focus:border-orange-500 focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-stone-700">City</label>
              <select
                value={city}
                onChange={(e) => setCity(e.target.value)}
                className="mt-1 w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm focus:border-orange-500 focus:outline-none"
              >
                {CITIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-stone-700">Default Budget (₹)</label>
              <input
                type="number"
                min={50}
                max={50000}
                value={defaultBudget}
                onChange={(e) => setDefaultBudget(Number(e.target.value))}
                className="mt-1 w-full rounded-xl border border-stone-300 px-3 py-2 text-sm focus:border-orange-500 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-stone-700">Delivery Address</label>
            <textarea
              rows={2}
              required
              value={address}
              onChange={(e) => setAddress(e.target.value)}
              className="mt-1 w-full rounded-xl border border-stone-300 px-3 py-2 text-sm focus:border-orange-500 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-stone-700">Diet Rule</label>
            <div className="mt-1.5 grid grid-cols-2 gap-2">
              {DIET_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setDiet(opt.value)}
                  className={`rounded-xl border px-3 py-2 text-left text-xs transition ${
                    diet === opt.value
                      ? "border-orange-600 bg-orange-50 text-orange-950"
                      : "border-stone-200 bg-white text-stone-700 hover:bg-stone-50"
                  }`}
                >
                  <div className="font-semibold">{opt.label}</div>
                  <div className="text-[11px] text-stone-500">{opt.description}</div>
                </button>
              ))}
            </div>
          </div>

          <div>
            <div className="flex items-center gap-1.5 text-xs font-medium text-stone-700">
              <ShieldAlert className="h-3.5 w-3.5 text-red-600" />
              Allergens Blocked in Code
            </div>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {ALLERGEN_OPTIONS.map((item) => {
                const active = allergens.includes(item.value);
                return (
                  <button
                    key={item.value}
                    type="button"
                    onClick={() => toggleAllergen(item.value)}
                    className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
                      active
                        ? "border-red-600 bg-red-50 text-red-800"
                        : "border-stone-200 bg-stone-50 text-stone-600 hover:bg-stone-100"
                    }`}
                  >
                    {active ? `✕ ${item.label}` : `+ ${item.label}`}
                  </button>
                );
              })}
            </div>
          </div>

          <button
            type="submit"
            disabled={saving}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-orange-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-orange-700 disabled:opacity-60"
          >
            {saving && <Loader2 className="h-4 w-4 animate-spin" />}
            Save Profile Changes
          </button>
        </form>

        <div className="border-t border-stone-200 p-4">
          <button
            type="button"
            onClick={handleLogout}
            className="flex w-full items-center justify-center gap-2 rounded-xl border border-stone-300 bg-white px-4 py-2 text-sm font-medium text-stone-700 hover:bg-stone-50"
          >
            <LogOut className="h-4 w-4" />
            Sign Out
          </button>
        </div>
      </div>
    </div>
  );
}
