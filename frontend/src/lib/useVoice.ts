import { useCallback, useEffect, useRef, useState } from "react";

export type VoiceLang = "en-IN" | "hi-IN";

interface BrowserSpeechRecognitionAlternative {
  readonly transcript: string;
  readonly confidence: number;
}

interface BrowserSpeechRecognitionResult {
  readonly isFinal: boolean;
  readonly length: number;
  [index: number]: BrowserSpeechRecognitionAlternative;
}

interface BrowserSpeechRecognitionResultList {
  readonly length: number;
  [index: number]: BrowserSpeechRecognitionResult;
}

interface BrowserSpeechRecognitionEvent extends Event {
  readonly resultIndex: number;
  readonly results: BrowserSpeechRecognitionResultList;
}

interface BrowserSpeechRecognitionErrorEvent extends Event {
  readonly error: string;
  readonly message?: string;
}

interface BrowserSpeechRecognition extends EventTarget {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  onstart: ((this: BrowserSpeechRecognition, ev: Event) => void) | null;
  onend: ((this: BrowserSpeechRecognition, ev: Event) => void) | null;
  onresult: ((this: BrowserSpeechRecognition, ev: BrowserSpeechRecognitionEvent) => void) | null;
  onerror: ((this: BrowserSpeechRecognition, ev: BrowserSpeechRecognitionErrorEvent) => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}

type BrowserSpeechRecognitionCtor = new () => BrowserSpeechRecognition;

declare global {
  interface Window {
    SpeechRecognition?: BrowserSpeechRecognitionCtor;
    webkitSpeechRecognition?: BrowserSpeechRecognitionCtor;
  }
}

const STORAGE_TTS = "twiggy_voice_tts";
const STORAGE_LANG = "twiggy_voice_lang";
const STORAGE_AUTOSEND = "twiggy_voice_autosend";

function getSpeechRecognitionCtor(): BrowserSpeechRecognitionCtor | null {
  if (typeof window === "undefined") return null;
  return window.SpeechRecognition ?? window.webkitSpeechRecognition ?? null;
}

export function cleanTextForSpeech(raw: string): string {
  let text = raw
    // Strip markdown links [label](url) -> label
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    // Remove code blocks and inline code backticks
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/`([^`]+)`/g, "$1")
    // Strip markdown formatting chars
    .replace(/[*_~#>]/g, " ")
    // Remove internal catalog / confirmation IDs like (D0001) or (R012)
    .replace(/\((?:[DR]\d{3,4}|ORD-[A-Z0-9]+)\)/gi, "")
    // Pronounce Indian Rupee prices naturally
    .replace(/₹\s*([\d,]+)/g, (_m, num: string) => `${num.replace(/,/g, "")} rupees`)
    // Replace bullet dots & newlines with gentle pauses
    .replace(/[•·]/g, ", ")
    .replace(/\n+/g, ". ")
    .replace(/\s+/g, " ")
    .trim();

  if (text.length > 520) {
    const cut = text.slice(0, 520);
    const lastPeriod = Math.max(cut.lastIndexOf(". "), cut.lastIndexOf("! "), cut.lastIndexOf("? "));
    text = lastPeriod > 220 ? cut.slice(0, lastPeriod + 1) : `${cut.trim()}…`;
  }
  return text;
}

function mapRecognitionError(code: string): string {
  switch (code) {
    case "not-allowed":
    case "service-not-allowed":
      return "Microphone permission denied. Allow microphone access in your browser settings.";
    case "no-speech":
      return "No speech detected. Tap the mic and speak clearly.";
    case "audio-capture":
      return "No microphone was found on this device.";
    case "network":
      return "Speech recognition network error. Please try again.";
    default:
      return "Voice input couldn't capture that. Please try again.";
  }
}

export interface UseVoiceOptions {
  onFinalTranscript: (transcript: string, autoSend: boolean) => void;
}

export function useVoice({ onFinalTranscript }: UseVoiceOptions) {
  const sttSupported = getSpeechRecognitionCtor() !== null;
  const ttsSupported = typeof window !== "undefined" && "speechSynthesis" in window;

  const [listening, setListening] = useState(false);
  const [interimTranscript, setInterimTranscript] = useState("");
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const [speaking, setSpeaking] = useState(false);
  const [speakingMessageId, setSpeakingMessageId] = useState<string | null>(null);

  const [voiceLang, setVoiceLangState] = useState<VoiceLang>(() => {
    try {
      const saved = window.localStorage.getItem(STORAGE_LANG);
      return saved === "hi-IN" ? "hi-IN" : "en-IN";
    } catch {
      return "en-IN";
    }
  });

  const [ttsEnabled, setTtsEnabledState] = useState<boolean>(() => {
    try {
      return window.localStorage.getItem(STORAGE_TTS) === "1";
    } catch {
      return false;
    }
  });

  const [autoSendVoice, setAutoSendVoiceState] = useState<boolean>(() => {
    try {
      const saved = window.localStorage.getItem(STORAGE_AUTOSEND);
      return saved === null ? true : saved === "1";
    } catch {
      return true;
    }
  });

  const recognitionRef = useRef<BrowserSpeechRecognition | null>(null);
  const onFinalRef = useRef(onFinalTranscript);
  const autoSendRef = useRef(autoSendVoice);

  useEffect(() => {
    onFinalRef.current = onFinalTranscript;
  }, [onFinalTranscript]);

  useEffect(() => {
    autoSendRef.current = autoSendVoice;
  }, [autoSendVoice]);

  const setVoiceLang = useCallback((lang: VoiceLang) => {
    setVoiceLangState(lang);
    try {
      window.localStorage.setItem(STORAGE_LANG, lang);
    } catch {
      /* ignore */
    }
  }, []);

  const stopSpeaking = useCallback(() => {
    if (!ttsSupported) return;
    try {
      window.speechSynthesis.cancel();
    } catch {
      /* ignore */
    }
    setSpeaking(false);
    setSpeakingMessageId(null);
  }, [ttsSupported]);

  const setTtsEnabled = useCallback(
    (next: boolean) => {
      setTtsEnabledState(next);
      if (!next) {
        stopSpeaking();
      }
      try {
        window.localStorage.setItem(STORAGE_TTS, next ? "1" : "0");
      } catch {
        /* ignore */
      }
    },
    [stopSpeaking]
  );

  const setAutoSendVoice = useCallback((next: boolean) => {
    setAutoSendVoiceState(next);
    try {
      window.localStorage.setItem(STORAGE_AUTOSEND, next ? "1" : "0");
    } catch {
      /* ignore */
    }
  }, []);

  const speak = useCallback(
    (rawText: string, messageId?: string) => {
      if (!ttsSupported) return;
      const cleaned = cleanTextForSpeech(rawText);
      if (!cleaned) return;

      try {
        window.speechSynthesis.cancel();
        const utterance = new SpeechSynthesisUtterance(cleaned);
        utterance.lang = voiceLang;
        utterance.rate = 1.04;
        utterance.pitch = 1.0;

        const voices = window.speechSynthesis.getVoices();
        if (voices.length > 0) {
          const exact = voices.find((v) => v.lang.toLowerCase() === voiceLang.toLowerCase());
          const indian = voices.find((v) => v.lang.toLowerCase().includes("-in"));
          const english = voices.find((v) => v.lang.toLowerCase().startsWith("en"));
          utterance.voice = exact ?? indian ?? english ?? null;
        }

        utterance.onstart = () => {
          setSpeaking(true);
          setSpeakingMessageId(messageId ?? null);
        };
        utterance.onend = () => {
          setSpeaking(false);
          setSpeakingMessageId(null);
        };
        utterance.onerror = () => {
          setSpeaking(false);
          setSpeakingMessageId(null);
        };

        window.speechSynthesis.speak(utterance);
      } catch {
        setSpeaking(false);
        setSpeakingMessageId(null);
      }
    },
    [ttsSupported, voiceLang]
  );

  const stopListening = useCallback(() => {
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {
        /* ignore */
      }
    }
    setListening(false);
    setInterimTranscript("");
  }, []);

  const startListening = useCallback(() => {
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) {
      setVoiceError("Voice input requires a browser with Web Speech API (Chrome or Edge).");
      return;
    }

    stopSpeaking();
    setVoiceError(null);
    setInterimTranscript("");

    if (recognitionRef.current) {
      try {
        recognitionRef.current.abort();
      } catch {
        /* ignore */
      }
      recognitionRef.current = null;
    }

    const recognition = new Ctor();
    recognition.lang = voiceLang;
    recognition.continuous = false;
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;

    let finalAccum = "";

    recognition.onstart = () => {
      setListening(true);
    };

    recognition.onresult = (event: BrowserSpeechRecognitionEvent) => {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const result = event.results[i];
        const piece = result[0]?.transcript ?? "";
        if (result.isFinal) {
          finalAccum += `${piece} `;
        } else {
          interim += piece;
        }
      }
      setInterimTranscript((finalAccum + interim).trim());
    };

    recognition.onerror = (event: BrowserSpeechRecognitionErrorEvent) => {
      if (event.error !== "aborted") {
        setVoiceError(mapRecognitionError(event.error));
      }
      setListening(false);
    };

    recognition.onend = () => {
      setListening(false);
      recognitionRef.current = null;
      const finalized = finalAccum.trim();
      setInterimTranscript("");
      if (finalized) {
        onFinalRef.current(finalized, autoSendRef.current);
      }
    };

    recognitionRef.current = recognition;
    try {
      recognition.start();
    } catch {
      setListening(false);
      setVoiceError("Could not start microphone. Please try again.");
    }
  }, [voiceLang, stopSpeaking]);

  const toggleListening = useCallback(() => {
    if (listening) {
      stopListening();
    } else {
      startListening();
    }
  }, [listening, startListening, stopListening]);

  const clearVoiceError = useCallback(() => setVoiceError(null), []);

  useEffect(() => {
    return () => {
      try {
        recognitionRef.current?.abort();
      } catch {
        /* ignore */
      }
      if (ttsSupported) {
        try {
          window.speechSynthesis.cancel();
        } catch {
          /* ignore */
        }
      }
    };
  }, [ttsSupported]);

  return {
    sttSupported,
    ttsSupported,
    listening,
    interimTranscript,
    voiceError,
    clearVoiceError,
    voiceLang,
    setVoiceLang,
    ttsEnabled,
    setTtsEnabled,
    autoSendVoice,
    setAutoSendVoice,
    speaking,
    speakingMessageId,
    startListening,
    stopListening,
    toggleListening,
    speak,
    stopSpeaking,
  };
}
