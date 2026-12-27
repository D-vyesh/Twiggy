import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { ArrowUp, Mic, MicOff, Square, Volume2, VolumeX, X } from "lucide-react";
import { cn } from "../lib/cn";
import type { VoiceLang } from "../lib/useVoice";

interface ComposerProps {
  onSend: (text: string) => void;
  onStop?: () => void;
  streaming?: boolean;
  disabled?: boolean;
  placeholder?: string;
  draftAppend?: { id: number; text: string } | null;
  onConsumeDraftAppend?: () => void;
  // B1 Voice ordering controls
  sttSupported?: boolean;
  ttsSupported?: boolean;
  listening?: boolean;
  interimTranscript?: string;
  voiceError?: string | null;
  onClearVoiceError?: () => void;
  voiceLang?: VoiceLang;
  onVoiceLangChange?: (lang: VoiceLang) => void;
  autoSendVoice?: boolean;
  onToggleAutoSendVoice?: () => void;
  ttsEnabled?: boolean;
  onToggleTts?: () => void;
  speaking?: boolean;
  onStopSpeaking?: () => void;
  onToggleListening?: () => void;
}

const MAX_LEN = 4000;

export function Composer({
  onSend,
  onStop,
  streaming = false,
  disabled = false,
  placeholder = 'Ask Genie in English or Hinglish, tap the mic to speak, or reply "yes" / "haan"…',
  draftAppend,
  onConsumeDraftAppend,
  sttSupported = false,
  ttsSupported = false,
  listening = false,
  interimTranscript = "",
  voiceError = null,
  onClearVoiceError,
  voiceLang = "en-IN",
  onVoiceLangChange,
  autoSendVoice = true,
  onToggleAutoSendVoice,
  ttsEnabled = false,
  onToggleTts,
  speaking = false,
  onStopSpeaking,
  onToggleListening,
}: ComposerProps) {
  const [text, setText] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (!draftAppend) return;
    setText((prev) => (prev.trim() ? `${prev.trim()} ${draftAppend.text}` : draftAppend.text));
    onConsumeDraftAppend?.();
    textareaRef.current?.focus();
  }, [draftAppend, onConsumeDraftAppend]);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "0px";
    el.style.height = `${Math.min(140, Math.max(44, el.scrollHeight))}px`;
  }, [text, interimTranscript]);

  const trimmed = text.trim();
  const canSend = !disabled && !streaming && !listening && trimmed.length > 0 && trimmed.length <= MAX_LEN;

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
    <div className="space-y-2">
      {listening && (
        <div className="flex items-center justify-between gap-2 rounded-xl border border-rose-200 bg-rose-50/90 px-3 py-2 text-xs text-rose-800 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-200">
          <div className="flex min-w-0 items-center gap-2">
            <span className="relative flex h-2.5 w-2.5 shrink-0">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-rose-400 opacity-75" />
              <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-rose-500" />
            </span>
            <span className="truncate font-semibold">
              {interimTranscript
                ? `“${interimTranscript}”`
                : `Listening (${voiceLang === "hi-IN" ? "Hindi / Hinglish" : "English IN"}) — speak your craving…`}
            </span>
          </div>
          {onToggleListening && (
            <button
              type="button"
              onClick={onToggleListening}
              className="shrink-0 rounded-lg bg-rose-600 px-2.5 py-1 text-[11px] font-bold text-white transition hover:bg-rose-700"
            >
              Done
            </button>
          )}
        </div>
      )}

      {voiceError && (
        <div className="flex items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50/90 px-3 py-1.5 text-[11.5px] font-medium text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
          <span>{voiceError}</span>
          {onClearVoiceError && (
            <button
              type="button"
              onClick={onClearVoiceError}
              aria-label="Dismiss voice notice"
              className="rounded-md p-0.5 hover:bg-amber-200/50 dark:hover:bg-white/10"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      )}

      <div className="rounded-2xl border border-stone-200/90 bg-white p-2 shadow-[0_4px_20px_-8px_rgba(28,25,23,0.12)] transition focus-within:border-brand-400 focus-within:ring-4 focus-within:ring-brand-500/15 dark:border-white/10 dark:bg-night-700">
        <div className="flex items-end gap-2">
          <textarea
            ref={textareaRef}
            rows={1}
            maxLength={MAX_LEN}
            value={listening && interimTranscript ? interimTranscript : text}
            disabled={disabled || streaming}
            readOnly={listening}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={placeholder}
            aria-label="Message Genie"
            className="max-h-36 min-h-11 flex-1 resize-none bg-transparent px-2.5 py-2.5 text-sm text-stone-900 placeholder:text-stone-400 focus:outline-none disabled:opacity-60 dark:text-stone-100 dark:placeholder:text-stone-500"
          />

          {onToggleListening && (
            <button
              type="button"
              onClick={onToggleListening}
              disabled={disabled || streaming || !sttSupported}
              title={
                !sttSupported
                  ? "Voice input needs Chrome or Edge (Web Speech API)"
                  : listening
                    ? "Stop voice recording"
                    : `Speak to Genie (${voiceLang === "hi-IN" ? "Hinglish / Hindi" : "English IN"})`
              }
              aria-label={listening ? "Stop voice input" : "Start voice input"}
              className={cn(
                "flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border transition-all",
                listening
                  ? "animate-pulse border-rose-500 bg-rose-500 text-white shadow-[0_0_0_4px_rgba(244,63,94,0.2)]"
                  : sttSupported
                    ? "border-stone-200/90 bg-stone-50 text-stone-700 hover:border-brand-300 hover:bg-brand-50 hover:text-brand-600 dark:border-white/10 dark:bg-white/[0.06] dark:text-stone-200 dark:hover:border-brand-500/40 dark:hover:text-brand-300"
                    : "cursor-not-allowed border-stone-200/60 bg-stone-50 text-stone-300 dark:border-white/5 dark:bg-white/[0.03] dark:text-stone-600"
              )}
            >
              {listening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
            </button>
          )}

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

        {(sttSupported || ttsSupported || text.length > 3200) && (
          <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 border-t border-stone-100 px-2 pt-1.5 text-[11px] dark:border-white/[0.06]">
            <div className="flex flex-wrap items-center gap-1.5">
              {sttSupported && onVoiceLangChange && (
                <div
                  className="inline-flex items-center rounded-lg bg-stone-100 p-0.5 dark:bg-white/[0.06]"
                  role="group"
                  aria-label="Voice input language"
                >
                  {(
                    [
                      { id: "en-IN", label: "EN-IN" },
                      { id: "hi-IN", label: "Hinglish" },
                    ] as const
                  ).map((opt) => (
                    <button
                      key={opt.id}
                      type="button"
                      disabled={listening}
                      onClick={() => onVoiceLangChange(opt.id)}
                      className={cn(
                        "rounded-md px-2 py-0.5 text-[10.5px] font-bold transition",
                        voiceLang === opt.id
                          ? "bg-white text-brand-700 shadow-2xs dark:bg-white/15 dark:text-brand-300"
                          : "text-stone-500 hover:text-stone-800 dark:text-stone-400 dark:hover:text-white"
                      )}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
              )}

              {sttSupported && onToggleAutoSendVoice && (
                <button
                  type="button"
                  onClick={onToggleAutoSendVoice}
                  className={cn(
                    "rounded-lg border px-2 py-0.5 text-[10.5px] font-semibold transition",
                    autoSendVoice
                      ? "border-brand-200 bg-brand-50 text-brand-700 dark:border-brand-500/30 dark:bg-brand-500/15 dark:text-brand-300"
                      : "border-stone-200 bg-transparent text-stone-500 hover:text-stone-800 dark:border-white/10 dark:text-stone-400"
                  )}
                >
                  Auto-send: {autoSendVoice ? "On" : "Off"}
                </button>
              )}

              {ttsSupported && onToggleTts && (
                <button
                  type="button"
                  onClick={onToggleTts}
                  className={cn(
                    "inline-flex items-center gap-1 rounded-lg border px-2 py-0.5 text-[10.5px] font-semibold transition",
                    ttsEnabled
                      ? "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/15 dark:text-emerald-300"
                      : "border-stone-200 bg-transparent text-stone-500 hover:text-stone-800 dark:border-white/10 dark:text-stone-400"
                  )}
                >
                  {ttsEnabled ? <Volume2 className="h-3 w-3" /> : <VolumeX className="h-3 w-3" />}
                  Voice replies: {ttsEnabled ? "On" : "Off"}
                </button>
              )}

              {speaking && onStopSpeaking && (
                <button
                  type="button"
                  onClick={onStopSpeaking}
                  className="inline-flex items-center gap-1 rounded-lg bg-stone-900 px-2 py-0.5 text-[10.5px] font-bold text-white transition hover:bg-stone-700 dark:bg-white dark:text-stone-900"
                >
                  <Square className="h-2.5 w-2.5 fill-current" /> Mute Genie
                </button>
              )}
            </div>

            {text.length > 3200 && (
              <span className="font-medium text-stone-400 tabular-nums">
                {text.length} / {MAX_LEN}
              </span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
