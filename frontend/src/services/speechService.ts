// Reads text aloud with the browser's speech synthesis. Only voices installed on this device are
// used: some browser voices send the text to a server, and questions can quote the candidate's CV.

const KEY = "ie.readAloud.v1";

const synth = (): SpeechSynthesis | null =>
  typeof window !== "undefined" && "speechSynthesis" in window ? window.speechSynthesis : null;

function localVoice(): SpeechSynthesisVoice | null {
  const voices = (synth()?.getVoices() ?? []).filter((v) => v.localService && v.lang.toLowerCase().startsWith("en"));
  return voices.find((v) => v.default) ?? voices[0] ?? null;
}

export const speechService = {
  available: () => localVoice() !== null,
  /** Voices load after the page does; the callback runs when the list changes. */
  onVoicesChanged(callback: () => void): () => void {
    const s = synth();
    s?.addEventListener("voiceschanged", callback);
    return () => s?.removeEventListener("voiceschanged", callback);
  },
  /** Returns false when nothing can be read aloud. */
  speak(text: string, onEnd: () => void, rate = 1): boolean {
    const s = synth();
    const voice = localVoice();
    if (!s || !voice) return false;
    s.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.voice = voice;
    u.lang = voice.lang;
    u.rate = rate;
    u.onend = onEnd;
    u.onerror = onEnd;
    s.speak(u);
    return true;
  },
  stop: () => synth()?.cancel(),
  /** Whether new questions are read aloud automatically (on unless turned off). */
  autoRead: {
    get(): boolean {
      try {
        return localStorage.getItem(KEY) !== "off";
      } catch {
        return true;
      }
    },
    set(on: boolean): void {
      try {
        localStorage.setItem(KEY, on ? "on" : "off");
      } catch {
        /* ignore */
      }
    },
  },
};
