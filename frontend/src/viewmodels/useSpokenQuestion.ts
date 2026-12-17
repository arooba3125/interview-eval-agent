import { useCallback, useEffect, useRef, useState } from "react"; // load React tools for functions, effects, stored values and state
import { speechService } from "../services/speechService"; // load speechService from our own "speechService" file

/**
 * ViewModel for hearing the question: reads each new question aloud when automatic reading is on,
 * and on request. Reading stops while `muted` (recording), so it never ends up in the answer.
 */
export function useSpokenQuestion(questionId: string, text: string, muted: boolean, rate = 1) { // reads the question aloud
  const [available, setAvailable] = useState(speechService.available); // is a voice available?
  const [auto, setAutoState] = useState(speechService.autoRead.get); // is automatic reading on?
  const [speaking, setSpeaking] = useState(false); // is it speaking now?
  const lastRead = useRef<string | null>(null); // the question read last
  /** Identifies the current reading, so the end event of a cancelled one is ignored. */
  const reading = useRef(0); // the number of this reading

  useEffect(() => speechService.onVoicesChanged(() => setAvailable(speechService.available())), []); // check again when voices are loaded

  const stop = useCallback(() => { // stop reading
    reading.current += 1; // the old reading no longer counts
    speechService.stop(); // stop the voice
    setSpeaking(false); // show that it is quiet
  }, []); // end of stop; set up only once

  const read = useCallback(() => { // read the question
    const id = ++reading.current; // a new number for this reading
    setSpeaking(speechService.speak(text, () => id === reading.current && setSpeaking(false), rate)); // speak, and show when it ends
  }, [text, rate]); // end of read; re-created or re-run when text, rate changes

  useEffect(() => { // run this code after the screen updates
    if (muted) stop(); // be quiet while recording
  }, [muted, stop]); // end of this effect; re-created or re-run when muted, stop changes

  useEffect(() => { // run this code after the screen updates
    if (!available || !auto || muted || lastRead.current === questionId) return; // stop if it should not be read, or was read already
    lastRead.current = questionId; // remember this question
    read(); // read it
  }, [questionId, available, auto, muted, read]); // end of this effect; re-created or re-run when questionId, available, auto, muted, read changes

  // Stop when the question changes or the page is left.
  useEffect( // clean up
    () => () => { // when the question changes or the page is left
      lastRead.current = null; // forget the last question
      stop(); // stop the voice
    }, // end of this small function
    [questionId, stop], // do it again when these change
  ); // end of this effect

  const setAuto = useCallback( // change automatic reading
    (on: boolean) => { // on or off
      speechService.autoRead.set(on); // save the choice
      lastRead.current = questionId; // turning it on applies from the next question
      setAutoState(on); // show the choice
      if (!on) stop(); // when it is turned off, stop the voice
    }, // end of this small function
    [questionId, stop], // make it new only when these change
  ); // end of setAuto

  return { available, auto, setAuto, speaking, read, stop }; // what the page can use
} // end of useSpokenQuestion function
