"use client";
import { useEffect, useRef, useState } from "react";
import { browserSpeech as speech } from "./speech";

type Props = { reply: string; disabled: boolean; onText: (text: string) => void };

export default function Voice({ reply, disabled, onText }: Props) {
  const [can, setCan] = useState({ listen: false, speak: false });
  const [listening, setListening] = useState(false);
  const [playing, setPlaying] = useState<"" | "playing" | "paused">("");
  const [auto, setAuto] = useState(false);
  const [error, setError] = useState("");
  const stopListening = useRef<(() => void) | null>(null);

  useEffect(() => {
    setCan({ listen: speech.canListen(), speak: speech.canSpeak() });
    return () => {
      stopListening.current?.();
      if (speech.canSpeak()) speech.stop();
    };
  }, []);

  function play() {
    setPlaying("playing");
    speech.speak(reply, () => setPlaying(""));
  }

  function silence() {
    speech.stop();
    setPlaying("");
  }

  useEffect(() => {
    if (auto && reply) play();
    // Speak only when a new reply arrives or reading is switched on.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reply, auto]);

  function toggleMic() {
    if (listening) return stopListening.current?.();
    setError("");
    if (can.speak) silence(); // so the microphone does not hear the reply
    try {
      stopListening.current = speech.listen({
        onText,
        onError: setError,
        onEnd: () => setListening(false),
      });
      setListening(true);
    } catch {
      setError("Could not start the microphone. Try again.");
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-2 text-sm">
      {can.listen && (
        <button type="button" disabled={disabled} aria-pressed={listening} onClick={toggleMic}
          className={listening ? "bg-haldi" : "border border-leaf text-leaf"}>
          {listening ? "Stop listening" : "Speak"}
        </button>
      )}
      {can.speak && (
        <>
          <label>
            <input type="checkbox" className="mr-1 !w-auto" checked={auto}
              onChange={(e) => { setAuto(e.target.checked); if (!e.target.checked) silence(); }} />
            Read replies aloud
          </label>
          {!!reply && !playing && <button type="button" onClick={play}>Play reply</button>}
          {playing && (
            <>
              <button type="button" onClick={() => {
                if (playing === "playing") speech.pause(); else speech.resume();
                setPlaying(playing === "playing" ? "paused" : "playing");
              }}>
                {playing === "playing" ? "Pause" : "Resume"}
              </button>
              <button type="button" onClick={silence}>Stop audio</button>
            </>
          )}
        </>
      )}
      {!can.listen && <span>Voice input is not supported in this browser.</span>}
      {listening && <span role="status">Listening. Check the words before you send.</span>}
      {error && <span role="alert" className="text-chilli">{error}</span>}
    </div>
  );
}
