import { useId } from "react";
import { useState } from "react";
import { Flame, Star } from "lucide-react";
import { cn } from "../../lib/cn";
import { cuisineVisual } from "../../lib/format";

const LOGO_SQUIRCLE =
  "M 20 0 H 44 C 57 0 64 7 64 20 V 44 C 64 57 57 64 44 64 H 20 C 7 64 0 57 0 44 V 20 C 0 7 7 0 20 0 Z";
const LOGO_SQUIRCLE_INSET =
  "M 20.5 1 H 43.5 C 56.2 1 63 7.8 63 20.5 V 43.5 C 63 56.2 56.2 63 43.5 63 H 20.5 C 7.8 63 1 56.2 1 43.5 V 20.5 C 1 7.8 7.8 1 20.5 1 Z";

export function LogoMark({ className }: { className?: string }) {
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const bgId = `tg-bg-${uid}`;
  const glowId = `tg-glow-${uid}`;
  const depthId = `tg-depth-${uid}`;
  const fgId = `tg-fg-${uid}`;
  const clipId = `tg-clip-${uid}`;
  const maskId = `tg-mask-${uid}`;

  return (
    <svg viewBox="0 0 64 64" className={cn("block h-full w-full", className)} aria-hidden="true">
      <defs>
        <linearGradient id={bgId} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#ffb357" />
          <stop offset="42%" stopColor="#f97316" />
          <stop offset="100%" stopColor="#e11d48" />
        </linearGradient>
        <radialGradient id={glowId} cx="22%" cy="14%" r="68%">
          <stop offset="0%" stopColor="#fff7ed" stopOpacity="0.38" />
          <stop offset="55%" stopColor="#fff7ed" stopOpacity="0.06" />
          <stop offset="100%" stopColor="#fff7ed" stopOpacity="0" />
        </radialGradient>
        <radialGradient id={depthId} cx="86%" cy="92%" r="60%">
          <stop offset="0%" stopColor="#9f1239" stopOpacity="0.34" />
          <stop offset="100%" stopColor="#9f1239" stopOpacity="0" />
        </radialGradient>
        <linearGradient id={fgId} x1="0" y1="0" x2="0.25" y2="1">
          <stop offset="0%" stopColor="#ffffff" />
          <stop offset="100%" stopColor="#fff3e8" />
        </linearGradient>
        <clipPath id={clipId}>
          <path d={LOGO_SQUIRCLE} />
        </clipPath>
        <mask id={maskId}>
          <rect width="64" height="64" fill="#ffffff" />
          {/* Unified sculptural Twiggy 'T' with smooth fillets & dynamic upward Genie wish-sweep */}
          <path
            d="M 16.4 27.4 C 20.1 22.8 26.4 21.8 33.0 22.0 C 37.5 22.1 40.9 20.9 43.6 18.6 C 44.8 17.6 46.2 19.2 45.0 20.7 C 42.1 24.4 37.8 26.6 32.8 26.8 C 31.3 26.9 30.8 27.7 30.7 29.2 L 30.0 41.5 C 29.9 43.5 29.0 44.8 28.2 44.8 C 27.4 44.8 26.5 43.5 26.4 41.5 L 25.7 29.2 C 25.6 27.7 25.0 27.0 23.4 27.1 C 21.1 27.3 19.1 28.0 17.6 29.0 C 16.2 29.9 15.3 28.6 16.4 27.4 Z"
            fill="#000000"
          />
          {/* Negative-space halo around the bursting 4-point Genie star */}
          <path
            d="M 46.2 6.0 C 47.3 13.1 49.9 15.7 57.0 16.8 C 49.9 17.9 47.3 20.5 46.2 27.6 C 45.1 20.5 42.5 17.9 35.4 16.8 C 42.5 15.7 45.1 13.1 46.2 6.0 Z"
            fill="#000000"
          />
        </mask>
      </defs>
      <g clipPath={`url(#${clipId})`}>
        <rect width="64" height="64" fill={`url(#${bgId})`} />
        <rect width="64" height="64" fill={`url(#${glowId})`} />
        <rect width="64" height="64" fill={`url(#${depthId})`} />
        <ellipse cx="28.2" cy="56.7" rx="8.6" ry="2" fill="#7c2d12" fillOpacity="0.22" />
        {/* Sculpted food-delivery pin with carved Twiggy 'T' */}
        <path
          d="M 28.2 55.6 C 26.9 55.6 10.4 41.9 10.4 27.8 C 10.4 17.6 18.4 9.6 28.2 9.6 C 38 9.6 46 17.6 46 27.8 C 46 41.9 29.5 55.6 28.2 55.6 Z"
          fill={`url(#${fgId})`}
          mask={`url(#${maskId})`}
        />
        {/* Radiant 4-point Genie star */}
        <path
          d="M 46.2 8.7 C 47.0 14.1 49.0 16.0 54.3 16.8 C 49.0 17.6 47.0 19.5 46.2 24.9 C 45.4 19.5 43.4 17.6 38.1 16.8 C 43.4 16.0 45.4 14.1 46.2 8.7 Z"
          fill="#ffffff"
        />
        <path d={LOGO_SQUIRCLE_INSET} fill="none" stroke="#ffffff" strokeOpacity="0.24" strokeWidth="1.25" />
      </g>
    </svg>
  );
}

export function Logo({ size = "md", showText = true, className }: { size?: "sm" | "md" | "lg"; showText?: boolean; className?: string }) {
  const box = size === "sm" ? "h-8 w-8" : size === "lg" ? "h-12 w-12" : "h-10 w-10";
  return (
    <div className={cn("group flex items-center gap-2.5", className)}>
      <div
        className={cn(
          "relative shrink-0 drop-shadow-[0_8px_16px_rgba(234,88,12,0.42)] transition-transform duration-300 ease-out group-hover:scale-[1.04]",
          box
        )}
      >
        <LogoMark />
      </div>
      {showText && (
        <div className="leading-none">
          <div className={cn("font-display font-extrabold tracking-tight text-stone-900 dark:text-white", size === "lg" ? "text-xl" : "text-[17px]")}>
            Twiggy <span className="text-brand-gradient">Genie</span>
          </div>
          {size !== "sm" && (
            <div className="mt-1 text-[10px] font-semibold uppercase tracking-[0.16em] text-stone-400">
              AI ordering · MCP
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/** Indian-style food classification marker: green square (veg), red triangle (non-veg), amber (egg). */
export function VegMark({ type, className }: { type: string; className?: string }) {
  const isVeg = type === "veg";
  const isEgg = type === "egg";
  const color = isVeg ? "border-emerald-600 text-emerald-600" : isEgg ? "border-amber-500 text-amber-500" : "border-red-600 text-red-600";
  const label = isVeg ? "Vegetarian" : isEgg ? "Contains egg" : "Non-vegetarian";
  return (
    <span
      title={label}
      aria-label={label}
      className={cn("inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-[4px] border-[1.5px] bg-white dark:bg-transparent", color, className)}
    >
      {isVeg || isEgg ? (
        <span className="h-2 w-2 rounded-full bg-current" />
      ) : (
        <span className="h-0 w-0 border-x-[4px] border-b-[7px] border-x-transparent border-b-current" />
      )}
    </span>
  );
}

export function SpiceMeter({ level, max = 5, className }: { level: number; max?: number; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-[1px]", className)} title={`Spice ${level}/${max}`} aria-label={`Spice level ${level} of ${max}`}>
      {Array.from({ length: max }).map((_, i) => (
        <Flame
          key={i}
          className={cn(
            "h-3 w-3",
            i < level ? "fill-current text-chili-500" : "text-stone-300 dark:text-stone-600"
          )}
          strokeWidth={2.2}
        />
      ))}
    </span>
  );
}

export function Rating({ value, className }: { value: number; className?: string }) {
  const tone =
    value >= 4
      ? "bg-emerald-600 text-white"
      : value >= 3.5
        ? "bg-amber-500 text-white"
        : "bg-stone-500 text-white";
  return (
    <span className={cn("inline-flex items-center gap-0.5 rounded-md px-1.5 py-0.5 text-[11px] font-bold tabular-nums", tone, className)}>
      {value.toFixed(1)}
      <Star className="h-2.5 w-2.5 fill-current" strokeWidth={0} />
    </span>
  );
}

export function Avatar({
  name,
  src,
  size = "md",
  className,
}: {
  name: string;
  src?: string | null;
  size?: "sm" | "md" | "lg";
  className?: string;
}) {
  const [imgFailed, setImgFailed] = useState(false);
  const initials = name
    .replace(/\(.*?\)/g, "")
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("") || "T";
  const dims = size === "sm" ? "h-7 w-7 text-[11px]" : size === "lg" ? "h-16 w-16 text-xl" : "h-9 w-9 text-sm";

  if (src && !imgFailed) {
    return (
      <img
        src={src}
        alt={name}
        referrerPolicy="no-referrer"
        onError={() => setImgFailed(true)}
        className={cn(
          "inline-block shrink-0 rounded-full object-cover ring-2 ring-white dark:ring-night-800",
          dims,
          className
        )}
      />
    );
  }

  return (
    <span className={cn("inline-flex shrink-0 items-center justify-center rounded-full bg-brand-gradient font-display font-bold text-white ring-2 ring-white dark:ring-night-800", dims, className)}>
      {initials}
    </span>
  );
}

interface DishImageProps {
  src?: string | null;
  alt: string;
  cuisine?: string;
  className?: string;
  imgClassName?: string;
  emojiClassName?: string;
  priority?: boolean;
}

/** Resilient food photograph with warm shimmer load and graceful cuisine-emoji fallback. */
export function DishImage({
  src,
  alt,
  cuisine = "",
  className,
  imgClassName,
  emojiClassName = "text-2xl",
  priority = false,
}: DishImageProps) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  const [loadedSrc, setLoadedSrc] = useState<string | null>(null);

  const cleanSrc = src?.trim() || "";
  const showImage = Boolean(cleanSrc) && failedSrc !== cleanSrc;
  const isLoaded = loadedSrc === cleanSrc;
  const visual = cuisineVisual(cuisine);

  return (
    <div
      className={cn(
        "relative overflow-hidden bg-gradient-to-br select-none",
        visual.gradient,
        className
      )}
    >
      {showImage ? (
        <>
          {!isLoaded && (
            <div
              aria-hidden="true"
              className="absolute inset-0 animate-pulse bg-stone-200/75 dark:bg-night-700"
            />
          )}
          <img
            src={cleanSrc}
            alt={alt}
            loading={priority ? "eager" : "lazy"}
            decoding="async"
            onLoad={() => setLoadedSrc(cleanSrc)}
            onError={() => setFailedSrc(cleanSrc)}
            className={cn(
              "h-full w-full object-cover transition-opacity duration-300",
              isLoaded ? "opacity-100" : "opacity-0",
              imgClassName
            )}
          />
        </>
      ) : (
        <div className="flex h-full w-full items-center justify-center">
          <span aria-hidden="true" className={cn("leading-none drop-shadow-sm", emojiClassName)}>
            {visual.emoji}
          </span>
        </div>
      )}
    </div>
  );
}
