export type Listener = {
  onText: (text: string) => void;
  onError: (message: string) => void;
  onEnd: () => void;
};

/** Implement this to swap in a paid speech service. */
export type SpeechProvider = {
  canListen: () => boolean;
  canSpeak: () => boolean;
  listen: (listener: Listener) => () => void; // returns stop
  speak: (text: string, onEnd: () => void) => void;
  pause: () => void;
  resume: () => void;
  stop: () => void;
};

// Indian English writes Hinglish in Roman letters, which the allergy detector can read.
const LANGUAGE = "en-IN";
const ERRORS: Record<string, string> = {
  "not-allowed": "Microphone access is blocked. Allow it in your browser's site settings.",
  "audio-capture": "No microphone was found.",
  "no-speech": "I didn't hear anything. Try again.",
  network: "Speech recognition needs a network connection.",
};

const recogniser = () =>
  (window as any).SpeechRecognition ?? (window as any).webkitSpeechRecognition;

export const browserSpeech: SpeechProvider = {
  canListen: () => !!recogniser(),
  canSpeak: () => "speechSynthesis" in window,
  listen({ onText, onError, onEnd }) {
    const r = new (recogniser())();
    r.lang = LANGUAGE;
    r.interimResults = true;
    r.onresult = (e: any) =>
      onText(Array.from(e.results, (x: any) => x[0].transcript).join(""));
    r.onerror = (e: any) => {
      if (e.error !== "aborted") onError(ERRORS[e.error] ?? "Speech recognition failed.");
    };
    r.onend = onEnd;
    r.start();
    return () => r.stop();
  },
  speak(text, onEnd) {
    speechSynthesis.cancel();
    // Short pieces: some browsers cut off long utterances.
    const pieces = text.replaceAll("**", "").replaceAll("₹", "rupees ")
      .split(/(?<=[.!?])\s+|\n+/).filter(Boolean);
    pieces.forEach((piece, i) => {
      const utterance = new SpeechSynthesisUtterance(piece);
      utterance.lang = LANGUAGE;
      if (i === pieces.length - 1) utterance.onend = onEnd;
      speechSynthesis.speak(utterance);
    });
  },
  pause: () => speechSynthesis.pause(),
  resume: () => speechSynthesis.resume(),
  stop: () => speechSynthesis.cancel(),
};
