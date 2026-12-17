// Reads text aloud with the browser's speech synthesis. Only voices installed on this device are
// used: some browser voices send the text to a server, and questions can quote the candidate's CV.

const KEY = "ie.readAloud.v1"; // the name used in the browser's storage

const synth = (): SpeechSynthesis | null => // get the browser's voice tool
  typeof window !== "undefined" && "speechSynthesis" in window ? window.speechSynthesis : null; // or null if there is none

function localVoice(): SpeechSynthesisVoice | null { // find an English voice on this computer
  const voices = (synth()?.getVoices() ?? []).filter((v) => v.localService && v.lang.toLowerCase().startsWith("en")); // only voices that work without internet
  return voices.find((v) => v.default) ?? voices[0] ?? null; // the standard one, or the first one
} // end of localVoice function

export const speechService = { // the functions other files use
  available: () => localVoice() !== null, // can text be read aloud?
  /** Voices load after the page does; the callback runs when the list changes. */
  onVoicesChanged(callback: () => void): () => void { // run a function when the voices are loaded
    const s = synth(); // the voice tool
    s?.addEventListener("voiceschanged", callback); // listen for changes
    return () => s?.removeEventListener("voiceschanged", callback); // give back a function that stops listening
  }, // end of the onVoicesChanged call
  /** Returns false when nothing can be read aloud. */
  speak(text: string, onEnd: () => void, rate = 1): boolean { // read a text aloud
    const s = synth(); // the voice tool
    const voice = localVoice(); // the voice
    if (!s || !voice) return false; // not possible
    s.cancel(); // stop what is being read now
    const u = new SpeechSynthesisUtterance(text); // the text to speak
    u.voice = voice; // with this voice
    u.lang = voice.lang; // in its language
    u.rate = rate; // at this speed
    u.onend = onEnd; // run this when it is done
    u.onerror = onEnd; // also when it fails
    s.speak(u); // start speaking
    return true; // it worked
  }, // end of the speak call
  stop: () => synth()?.cancel(), // stop reading
  /** Whether new questions are read aloud automatically (on unless turned off). */
  autoRead: { // the switch for automatic reading
    get(): boolean { // is it on?
      try { // try the steps below and catch any error
        return localStorage.getItem(KEY) !== "off"; // on, unless the user turned it off
      } catch { // if something went wrong
        return true; // on if the storage can not be read
      } // end of the error handling
    }, // end of the get call
    set(on: boolean): void { // change it
      try { // try the steps below and catch any error
        localStorage.setItem(KEY, on ? "on" : "off"); // save the choice
      } catch { // if something went wrong
        /* ignore */
      } // end of the error handling
    }, // end of the set call
  }, // end of autoRead
}; // end of speechService
