import { useCallback, useEffect, useRef, useState } from "react";
import type { AnswerScoreResult } from "../domain/types";
import { scoreAnswer } from "../services/answerScoreApi";

/** "skipped": the answer was submitted without a transcript, so nothing was sent. */
export type AnswerScoreStatus = "idle" | "skipped" | "loading" | "success" | "error";

export interface AnswerScoreState {
  status: AnswerScoreStatus;
  result: AnswerScoreResult | null;
  error: string | null;
}

const IDLE: AnswerScoreState = { status: "idle", result: null, error: null };

/** ViewModel for scoring one answer's content. The interview viewmodel saves the result. */
export function useAnswerScore() {
  const [state, setState] = useState<AnswerScoreState>(IDLE);
  const [input, setInput] = useState({ question: "", transcript: "" });
  const controller = useRef<AbortController | null>(null);

  useEffect(() => () => controller.current?.abort(), []);

  const analyze = useCallback(async (question: string, transcript: string) => {
    controller.current?.abort();
    const text = transcript.trim();
    setInput({ question, transcript: text });
    if (!text) {
      setState({ ...IDLE, status: "skipped" });
      return;
    }
    const c = new AbortController();
    controller.current = c;
    setState({ status: "loading", result: null, error: null });
    try {
      const result = await scoreAnswer(question, text, c.signal);
      if (!c.signal.aborted) setState({ status: "success", result, error: null });
    } catch (e) {
      if (c.signal.aborted) return;
      setState({ status: "error", result: null, error: e instanceof Error ? e.message : "Answer scoring failed." });
    }
  }, []);

  const retry = useCallback(() => void analyze(input.question, input.transcript), [analyze, input]);

  const reset = useCallback(() => {
    controller.current?.abort();
    setState(IDLE);
  }, []);

  return { ...state, analyze, retry, reset };
}

export type AnswerScoreViewModel = ReturnType<typeof useAnswerScore>;
