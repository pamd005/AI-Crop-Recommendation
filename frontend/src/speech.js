import { useEffect, useState } from "react";

const synth = typeof window === "undefined" ? undefined : window.speechSynthesis;

// Read-aloud uses the device's voices. A voice for another language is never substituted.
export function useSpeech(locale) {
  const [voices, setVoices] = useState(() => synth?.getVoices() ?? []);
  const [speaking, setSpeaking] = useState(false);

  useEffect(() => {
    if (!synth) return undefined;
    const update = () => setVoices(synth.getVoices());
    update();
    synth.addEventListener("voiceschanged", update);
    return () => synth.removeEventListener("voiceschanged", update);
  }, []);

  useEffect(() => () => synth?.cancel(), [locale]);

  const language = locale.split("-")[0];
  const matches = voices.filter((v) => v.lang.toLowerCase().split(/[-_]/)[0] === language);
  const voice = matches.find((v) => v.lang.replace("_", "-") === locale) ?? matches[0];

  function stop() {
    synth?.cancel();
    setSpeaking(false);
  }

  function speak(text) {
    stop();
    if (!voice) return;
    // Some browsers cut off long utterances, so speak sentence by sentence.
    const parts = text.split(/(?<=[.।?!])\s+/);
    parts.forEach((part, index) => {
      const utterance = new SpeechSynthesisUtterance(part);
      utterance.voice = voice;
      utterance.lang = voice.lang;
      if (index === parts.length - 1) utterance.onend = () => setSpeaking(false);
      synth.speak(utterance);
    });
    setSpeaking(true);
  }

  return { available: Boolean(voice), speaking, speak, stop };
}
