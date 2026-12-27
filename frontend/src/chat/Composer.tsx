import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { ArrowUp, Square } from "lucide-react";
import { cn } from "../lib/cn";

interface ComposerProps {
  onSend: (text: string) => void;
  onStop?: () => void;
  streaming?: boolean;
  disabled?: boolean;
  placeholder?: string;
}

const MAX_LEN = 4000;

export function Composer({
  onSend,
  onStop,
  streaming = false,
  disabled = false,
  placeholder = 'Ask Genie to order food, edit your cart ("make it two"), or reply "yes" to confirm…',
}: ComposerProps) {
  const [text, setText] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "0px";
    el.style.height = `${Math.min(140, Math.max(44, el.scrollHeight))}px`;
  }, [text]);

  const trimmed = text.trim();
  const canSend = !disabled && !streaming && trimmed.length > 0 && trimmed.length <= MAX_LEN;

  const submit = () => {
    if (!canSend) return;
    onSend(trimmed);
    setText("");
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  };

  return (
    <div className="rounded-2xl border border-stone-200/90 bg-white p-2 shadow-[0_4px_20px_-8px_rgba(28,25,23,0.12)] transition focus-within:border-brand-400 focus-within:ring-4 focus-within:ring-brand-500/15 dark:border-white/10 dark:bg-night-700">
      <div className="flex items-end gap-2">
        <textarea
          ref={textareaRef}
          rows={1}
          maxLength={MAX_LEN}
          value={text}
          disabled={disabled || streaming}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          aria-label="Message Genie"
          className="max-h-36 min-h-11 flex-1 resize-none bg-transparent px-2.5 py-2.5 text-sm text-stone-900 placeholder:text-stone-400 focus:outline-none disabled:opacity-60 dark:text-stone-100 dark:placeholder:text-stone-500"
        />
        {streaming && onStop ? (
          <button
            type="button"
            onClick={onStop}
            aria-label="Stop generating"
            className="inline-flex h-10 shrink-0 items-center gap-1.5 rounded-xl bg-stone-900 px-3.5 text-xs font-bold text-white transition hover:bg-stone-800 dark:bg-white dark:text-stone-900 dark:hover:bg-stone-200"
          >
            <Square className="h-3 w-3 fill-current" /> Stop
          </button>
        ) : (
          <button
            type="button"
            onClick={submit}
            disabled={!canSend}
            aria-label="Send message"
            className={cn(
              "flex h-10 w-10 shrink-0 items-center justify-center rounded-xl transition-all",
              canSend
                ? "bg-brand-gradient text-white shadow-[0_8px_18px_-6px_rgba(234,88,12,0.75)] hover:brightness-105 active:scale-95"
                : "bg-stone-100 text-stone-400 dark:bg-white/[0.06] dark:text-stone-500"
            )}
          >
            <ArrowUp className="h-4 w-4" strokeWidth={2.6} />
          </button>
        )}
      </div>
      {text.length > 3200 && (
        <div className="px-2.5 pb-1 text-right text-[10.5px] font-medium text-stone-400 tabular-nums">
          {text.length} / {MAX_LEN}
        </div>
      )}
    </div>
  );
}
