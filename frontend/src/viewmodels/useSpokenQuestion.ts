import { useCallback, useEffect, useRef, useState } from "react";
import { speechService } from "../services/speechService";

/**
 * ViewModel for hearing the question: reads each new question aloud when automatic reading is on,
 * and on request. Reading stops while `muted` (recording), so it never ends up in the answer.
 */
export function useSpokenQuestion(questionId: string, text: string, muted: boolean, rate = 1) {
  const [available, setAvailable] = useState(speechService.available);
  const [auto, setAutoState] = useState(speechService.autoRead.get);
  const [speaking, setSpeaking] = useState(false);
  const lastRead = useRef<string | null>(null);
  /** Identifies the current reading, so the end event of a cancelled one is ignored. */
  const reading = useRef(0);

  useEffect(() => speechService.onVoicesChanged(() => setAvailable(speechService.available())), []);

  const stop = useCallback(() => {
    reading.current += 1;
    speechService.stop();
    setSpeaking(false);
  }, []);

  const read = useCallback(() => {
    const id = ++reading.current;
    setSpeaking(speechService.speak(text, () => id === reading.current && setSpeaking(false), rate));
  }, [text, rate]);

  useEffect(() => {
    if (muted) stop();
  }, [muted, stop]);

  useEffect(() => {
    if (!available || !auto || muted || lastRead.current === questionId) return;
    lastRead.current = questionId;
    read();
  }, [questionId, available, auto, muted, read]);

  // Stop when the question changes or the page is left.
  useEffect(
    () => () => {
      lastRead.current = null;
      stop();
    },
    [questionId, stop],
  );

  const setAuto = useCallback(
    (on: boolean) => {
      speechService.autoRead.set(on);
      lastRead.current = questionId; // turning it on applies from the next question
      setAutoState(on);
      if (!on) stop();
    },
    [questionId, stop],
  );

  return { available, auto, setAuto, speaking, read, stop };
}
