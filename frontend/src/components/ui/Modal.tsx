import { useEffect, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { X } from "lucide-react";
import { cn } from "../../lib/cn";

function useLockBody(active: boolean) {
  useEffect(() => {
    if (!active) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = prev;
    };
  }, [active]);
}

function useEscape(active: boolean, onClose: () => void) {
  const ref = useRef(onClose);
  ref.current = onClose;
  useEffect(() => {
    if (!active) return;
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Escape") ref.current();
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [active]);
}

export function CloseButton({ onClick, label = "Close", className }: { onClick: () => void; label?: string; className?: string }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      className={cn(
        "flex h-9 w-9 items-center justify-center rounded-full text-stone-500 transition hover:bg-stone-100 hover:text-stone-900 dark:text-stone-400 dark:hover:bg-white/10 dark:hover:text-white",
        className
      )}
    >
      <X className="h-5 w-5" />
    </button>
  );
}

interface ModalProps {
  open: boolean;
  onClose: () => void;
  children: ReactNode;
  className?: string;
  labelledBy?: string;
}

export function Modal({ open, onClose, children, className, labelledBy }: ModalProps) {
  const panelRef = useRef<HTMLDivElement>(null);
  useLockBody(open);
  useEscape(open, onClose);

  useEffect(() => {
    if (open) panelRef.current?.focus();
  }, [open]);

  if (!open) return null;

  return createPortal(
    <div className="fixed inset-0 z-[60] flex items-end justify-center sm:items-center sm:p-4">
      <div
        className="absolute inset-0 animate-fade-in bg-stone-950/45 backdrop-blur-sm"
        onClick={onClose}
        aria-hidden="true"
      />
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy}
        tabIndex={-1}
        className={cn(
          "relative max-h-[92vh] w-full animate-sheet-in overflow-y-auto rounded-t-[28px] bg-white shadow-2xl outline-none sm:animate-scale-in sm:rounded-[28px] dark:bg-night-800 dark:ring-1 dark:ring-white/10",
          className
        )}
      >
        {children}
      </div>
    </div>,
    document.body
  );
}

interface DrawerProps {
  open: boolean;
  onClose: () => void;
  children: ReactNode;
  className?: string;
  labelledBy?: string;
  /** "right" = side drawer on sm+, bottom sheet on mobile. "bottom" = always a bottom sheet. */
  side?: "right" | "bottom";
}

export function Drawer({ open, onClose, children, className, labelledBy, side = "right" }: DrawerProps) {
  const panelRef = useRef<HTMLDivElement>(null);
  useLockBody(open);
  useEscape(open, onClose);

  useEffect(() => {
    if (open) panelRef.current?.focus();
  }, [open]);

  if (!open) return null;

  const isRight = side === "right";

  return createPortal(
    <div className={cn("fixed inset-0 z-[55] flex", isRight ? "items-end sm:items-stretch sm:justify-end" : "items-end")}>
      <div
        className="absolute inset-0 animate-fade-in bg-stone-950/40 backdrop-blur-sm"
        onClick={onClose}
        aria-hidden="true"
      />
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy}
        tabIndex={-1}
        className={cn(
          "relative flex max-h-[90vh] w-full animate-sheet-in flex-col overflow-hidden rounded-t-[28px] bg-white shadow-2xl outline-none dark:bg-night-800 dark:ring-1 dark:ring-white/10",
          isRight && "sm:h-full sm:max-h-none sm:max-w-lg sm:animate-slide-in-right sm:rounded-none sm:rounded-l-[28px]",
          className
        )}
      >
        <div className={cn("mx-auto mt-2.5 h-1.5 w-10 shrink-0 rounded-full bg-stone-300 dark:bg-white/15", isRight && "sm:hidden")} />
        {children}
      </div>
    </div>,
    document.body
  );
}
