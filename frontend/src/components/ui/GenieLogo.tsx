import { useId } from "react";
import { cn } from "../../lib/cn";

const SQUIRCLE_PATH =
  "M 20 0 H 44 C 57 0 64 7 64 20 V 44 C 64 57 57 64 44 64 H 20 C 7 64 0 57 0 44 V 20 C 0 7 7 0 20 0 Z";
const SQUIRCLE_INSET =
  "M 20.5 1 H 43.5 C 56.2 1 63 7.8 63 20.5 V 43.5 C 63 56.2 56.2 63 43.5 63 H 20.5 C 7.8 63 1 56.2 1 43.5 V 20.5 C 1 7.8 7.8 1 20.5 1 Z";

const SIZE_MAP = {
  xs: "h-6 w-6",
  sm: "h-8 w-8",
  md: "h-9 w-9",
  lg: "h-12 w-12",
} as const;

interface GenieAvatarProps {
  size?: keyof typeof SIZE_MAP;
  shape?: "squircle" | "circle";
  className?: string;
}

/**
 * Brand-unified Aladdin / Arabian Nights Genie emblem.
 * Features a friendly turbaned Genie with glowing jewel & curled goatee emerging
 * in a graceful magic swirl from a golden Arabian lamp on Twiggy's sunset gradient.
 */
export function GenieAvatar({ size = "md", shape = "squircle", className }: GenieAvatarProps) {
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const bgId = `gn-bg-${uid}`;
  const glowId = `gn-glow-${uid}`;
  const depthId = `gn-depth-${uid}`;
  const genieId = `gn-fg-${uid}`;
  const goldId = `gn-gold-${uid}`;
  const clipId = `gn-clip-${uid}`;

  return (
    <span
      className={cn(
        "relative inline-flex shrink-0 items-center justify-center select-none drop-shadow-[0_4px_10px_rgba(234,88,12,0.34)]",
        SIZE_MAP[size],
        className
      )}
    >
      <svg viewBox="0 0 64 64" className="block h-full w-full" aria-hidden="true">
        <defs>
          <linearGradient id={bgId} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#ffb357" />
            <stop offset="44%" stopColor="#f97316" />
            <stop offset="100%" stopColor="#e11d48" />
          </linearGradient>
          <radialGradient id={glowId} cx="24%" cy="14%" r="68%">
            <stop offset="0%" stopColor="#fff7ed" stopOpacity="0.36" />
            <stop offset="55%" stopColor="#fff7ed" stopOpacity="0.06" />
            <stop offset="100%" stopColor="#fff7ed" stopOpacity="0" />
          </radialGradient>
          <radialGradient id={depthId} cx="86%" cy="92%" r="60%">
            <stop offset="0%" stopColor="#9f1239" stopOpacity="0.32" />
            <stop offset="100%" stopColor="#9f1239" stopOpacity="0" />
          </radialGradient>
          <linearGradient id={genieId} x1="0.2" y1="0" x2="0.8" y2="1">
            <stop offset="0%" stopColor="#ffffff" />
            <stop offset="100%" stopColor="#ffedd5" />
          </linearGradient>
          <linearGradient id={goldId} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#fef9c3" />
            <stop offset="55%" stopColor="#fde047" />
            <stop offset="100%" stopColor="#fbbf24" />
          </linearGradient>
          <clipPath id={clipId}>
            {shape === "circle" ? <circle cx="32" cy="32" r="32" /> : <path d={SQUIRCLE_PATH} />}
          </clipPath>
        </defs>

        <g clipPath={`url(#${clipId})`}>
          {/* Warm Twiggy sunset backdrop */}
          <rect width="64" height="64" fill={`url(#${bgId})`} />
          <rect width="64" height="64" fill={`url(#${glowId})`} />
          <rect width="64" height="64" fill={`url(#${depthId})`} />

          {/* Subtle grounding shadow under the magic lamp */}
          <ellipse cx="29.5" cy="56.4" rx="13.5" ry="2.1" fill="#7c2d12" fillOpacity="0.26" />

          {/* Radiant Arabian magic wish-stars */}
          <path
            d="M 51.5 10.5 C 52.1 14.0 53.4 15.3 56.9 15.9 C 53.4 16.5 52.1 17.8 51.5 21.3 C 50.9 17.8 49.6 16.5 46.1 15.9 C 49.6 15.3 50.9 14.0 51.5 10.5 Z"
            fill={`url(#${goldId})`}
          />
          <circle cx="13.2" cy="18.5" r="1.55" fill="#fef9c3" fillOpacity="0.92" />

          {/* Ethereal magic smoke tail flowing out of the lamp spout into the Genie's torso */}
          <path
            d="M 48.2 42.6 C 51.8 40.4 51.8 36.2 47.4 35.1 C 43.4 34.1 40.4 35.4 39.8 32.8 C 39.3 30.8 37.8 29.4 35.4 28.9 L 23.8 28.9 C 20.6 29.5 18.8 32.0 19.6 34.8 C 20.6 38.0 25.0 39.4 31.2 38.9 C 36.0 38.5 40.8 38.2 44.2 39.7 C 46.2 40.6 46.6 42.0 47.2 43.1 Z"
            fill={`url(#${genieId})`}
            fillOpacity="0.92"
          />

          {/* Subtle collar / golden sash accent across the Genie's shoulders */}
          <path
            d="M 22.8 31.6 Q 29.6 34.4 36.4 31.6"
            fill="none"
            stroke="#f97316"
            strokeOpacity="0.45"
            strokeWidth="1.4"
            strokeLinecap="round"
          />

          {/* Genie's stylized ears + golden hoop earrings */}
          <circle cx="20.4" cy="22.8" r="2.2" fill={`url(#${genieId})`} />
          <circle cx="38.8" cy="22.8" r="2.2" fill={`url(#${genieId})`} />
          <circle cx="19.8" cy="25.0" r="1.25" fill="none" stroke={`url(#${goldId})`} strokeWidth="1.2" />
          <circle cx="39.4" cy="25.0" r="1.25" fill="none" stroke={`url(#${goldId})`} strokeWidth="1.2" />

          {/* Genie's friendly rounded face */}
          <path
            d="M 21.0 21.4 C 21.0 16.8 24.8 14.4 29.6 14.4 C 34.4 14.4 38.2 16.8 38.2 21.4 C 38.2 26.2 34.7 30.2 29.6 30.4 C 24.5 30.2 21.0 26.2 21.0 21.4 Z"
            fill={`url(#${genieId})`}
          />

          {/* Iconic Aladdin Genie curled goatee / chin beard */}
          <path
            d="M 27.6 29.6 C 28.0 32.0 29.4 33.4 31.4 33.1 C 32.5 32.9 33.0 32.0 32.4 31.4 C 31.7 30.8 30.8 31.6 30.2 31.1 C 30.6 30.5 31.1 29.9 31.5 29.5 Z"
            fill="#c2410c"
          />

          {/* Expressive warm eyes & cheerful Aladdin smile */}
          <path
            d="M 24.4 22.0 Q 26.2 20.1 28.0 22.0"
            fill="none"
            stroke="#c2410c"
            strokeWidth="1.85"
            strokeLinecap="round"
          />
          <path
            d="M 31.2 22.0 Q 33.0 20.1 34.8 22.0"
            fill="none"
            stroke="#c2410c"
            strokeWidth="1.85"
            strokeLinecap="round"
          />
          <path
            d="M 26.1 25.4 Q 29.6 28.1 33.1 25.4"
            fill="none"
            stroke="#c2410c"
            strokeWidth="1.85"
            strokeLinecap="round"
          />

          {/* Arabian Nights folded turban & plume */}
          <path
            d="M 29.6 6.2 C 32.4 6.4 34.0 8.5 32.8 11.2 L 29.6 11.6 C 28.1 9.4 28.0 7.2 29.6 6.2 Z"
            fill={`url(#${goldId})`}
          />
          <path
            d="M 18.6 18.8 C 17.6 13.8 22.2 9.4 29.6 9.4 C 37.0 9.4 41.6 13.8 40.6 18.8 C 39.8 19.8 38.2 20.0 36.6 19.3 C 34.4 18.4 32.1 18.0 29.6 18.0 C 27.1 18.0 24.8 18.4 22.6 19.3 C 21.0 20.0 19.4 19.8 18.6 18.8 Z"
            fill={`url(#${genieId})`}
          />
          {/* Subtle turban wrap folds */}
          <path
            d="M 21.4 14.5 Q 25.4 12.2 28.2 14.6"
            fill="none"
            stroke="#ea580c"
            strokeOpacity="0.34"
            strokeWidth="1.25"
            strokeLinecap="round"
          />
          <path
            d="M 37.8 14.5 Q 33.8 12.2 31.0 14.6"
            fill="none"
            stroke="#ea580c"
            strokeOpacity="0.34"
            strokeWidth="1.25"
            strokeLinecap="round"
          />
          {/* Turban golden brooch & glowing ruby gem */}
          <ellipse cx="29.6" cy="14.9" rx="2.9" ry="3.3" fill={`url(#${goldId})`} />
          <path
            d="M 29.6 12.6 L 31.3 14.9 L 29.6 17.2 L 27.9 14.9 Z"
            fill="#e11d48"
          />

          {/* Classic Arabian Magic Lamp (handle, lid, curved vessel, spout, pedestal) */}
          <path
            d="M 18.2 48.2 C 12.2 48.2 11.4 42.2 16.6 42.2 C 18.8 42.2 20.2 43.8 20.8 45.2"
            fill="none"
            stroke={`url(#${goldId})`}
            strokeWidth="2.5"
            strokeLinecap="round"
          />
          {/* Lamp domed lid + finial */}
          <path
            d="M 23.6 45.6 Q 29.2 41.8 34.8 45.6 Z"
            fill={`url(#${goldId})`}
          />
          <circle cx="29.2" cy="41.8" r="1.45" fill="#fef9c3" />
          {/* Lamp body sweeping into curved right spout */}
          <path
            d="M 20.2 45.6 C 23.8 44.8 33.8 44.8 37.2 45.6 C 41.6 45.8 45.6 44.2 49.4 41.6 C 50.4 41.0 51.4 42.2 50.4 43.4 C 46.8 47.6 42.6 51.6 36.2 52.6 L 23.2 52.6 C 18.8 51.8 17.6 47.2 20.2 45.6 Z"
            fill={`url(#${goldId})`}
          />
          {/* Lamp specular highlight */}
          <path
            d="M 23.4 48.2 Q 29.6 49.4 36.2 48.2"
            fill="none"
            stroke="#ffffff"
            strokeOpacity="0.6"
            strokeWidth="1.3"
            strokeLinecap="round"
          />
          {/* Lamp pedestal foot */}
          <path
            d="M 25.0 52.4 L 33.8 52.4 L 36.0 55.2 L 22.8 55.2 Z"
            fill={`url(#${goldId})`}
          />

          {/* Crisp inner glass rim */}
          {shape === "circle" ? (
            <circle cx="32" cy="32" r="31" fill="none" stroke="#ffffff" strokeOpacity="0.24" strokeWidth="1.25" />
          ) : (
            <path d={SQUIRCLE_INSET} fill="none" stroke="#ffffff" strokeOpacity="0.24" strokeWidth="1.25" />
          )}
        </g>
      </svg>
    </span>
  );
}

/**
 * Crisp 24x24 currentColor silhouette of Aladdin's Genie emerging from a magic lamp,
 * optimized for 14px-18px UI slots (workspace tabs and CTA buttons).
 */
export function GenieIcon({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={cn("h-4 w-4 shrink-0", className)}
      aria-hidden="true"
    >
      {/* Turbaned Genie head */}
      <path d="M8.5 7.2C8.5 5 10.1 3.6 12 3.6c1.9 0 3.5 1.4 3.5 3.6" />
      <circle cx="12" cy="5.6" r="0.8" fill="currentColor" stroke="none" />
      <path d="M9.2 7.5c0 1.8 1.2 3.1 2.8 3.1s2.8-1.3 2.8-3.1" />
      {/* Ethereal swirl connecting Genie to lamp spout */}
      <path d="M12 10.6c0 1.8 1.4 2.4 3.6 2.8 1.7.3 2.8 1.1 3.2 2.4" />
      {/* Arabian magic lamp */}
      <path d="M5.5 17.5c-1.8 0-2.2-2.2-.4-2.2h.8" />
      <path d="M6.2 16.2h7.6c2 0 3.8-.7 5.5-2-.9 2.6-2.8 4.4-5.4 4.8H8.3c-1.5 0-2.4-1.2-2.1-2.8Z" />
      <path d="M9 19l-1 1.6h6.4L13.4 19" />
      {/* Wish star */}
      <path d="M19.2 4.2l.4 1.3 1.3.4-1.3.4-.4 1.3-.4-1.3-1.3-.4 1.3-.4.4-1.3Z" fill="currentColor" stroke="none" />
    </svg>
  );
}
