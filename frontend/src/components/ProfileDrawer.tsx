import { useEffect, useState, type FormEvent } from "react";
import { Check, IndianRupee, LogOut, MapPin, ShieldAlert, ShieldCheck, User } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { CITIES, type DietType } from "../lib/types";
import { AllergenPicker, DietPicker } from "../profile/Pickers";
import { Button } from "./ui/Button";
import { FormSection, Input, Label, Select, Textarea } from "./ui/Field";
import { Avatar } from "./ui/Food";
import { CloseButton, Drawer } from "./ui/Modal";

interface ProfileDrawerProps {
  isOpen: boolean;
  onClose: () => void;
}

export function ProfileDrawer({ isOpen, onClose }: ProfileDrawerProps) {
  const { user, updateProfile, logout } = useAuth();
  const toast = useToast();

  const [name, setName] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [address, setAddress] = useState("");
  const [diet, setDiet] = useState<DietType>("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [defaultBudget, setDefaultBudget] = useState<number>(500);

  const [saving, setSaving] = useState(false);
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
    }
  }, [user, isOpen]);

  if (!user) return null;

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
        default_budget: Number(defaultBudget) || 500,
      });
      toast.success("Profile & guardrails saved", {
        description: "Catalog filters and cart checks updated immediately.",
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

  return (
    <Drawer open={isOpen} onClose={onClose} labelledBy="profile-drawer-title" className="sm:max-w-md">
      {/* Gradient header */}
      <div className="relative shrink-0 overflow-clip bg-brand-gradient px-6 pb-6 pt-6 text-white">
        <div className="pointer-events-none absolute -right-12 -top-12 h-40 w-40 rounded-full bg-white/15 blur-2xl" />
        <div className="relative flex items-center gap-4 pr-10">
          <Avatar name={user.name} size="lg" className="ring-4 ring-white/25 dark:ring-white/25" />
          <div className="min-w-0">
            <h2 id="profile-drawer-title" className="truncate text-xl font-extrabold">
              {user.name}
            </h2>
            <p className="truncate text-xs text-white/85">{user.email}</p>
            <span className="mt-2 inline-flex items-center gap-1 rounded-full bg-white/20 px-2.5 py-0.5 text-[10.5px] font-bold backdrop-blur">
              <ShieldCheck className="h-3 w-3" /> Code-enforced guardrails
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
        </FormSection>

        <FormSection title="Dietary rule" icon={<ShieldCheck className="h-3.5 w-3.5" />}>
          <DietPicker value={diet} onChange={setDiet} />
        </FormSection>

        <FormSection title="Blocked allergens" icon={<ShieldAlert className="h-3.5 w-3.5 text-red-500" />}>
          <AllergenPicker value={allergens} onChange={setAllergens} />
        </FormSection>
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
