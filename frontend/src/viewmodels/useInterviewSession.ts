import { useCallback, useEffect, useRef, useState } from "react";
import { interviewApi } from "../services/interviewApi";
import { historyStore } from "../services/historyStore";
import { submitAnswerForAnalysis } from "../services/answerJobsApi";
import type { Question, SessionRecord } from "../domain/types";

/** "saving": the recording is being handed to the backend (a second or two, no analysis yet). */
export type Phase = "loading" | "answering" | "saving" | "done" | "error";

/**
 * ViewModel for the interview loop: question -> record -> submit -> next question.
 * Each submitted answer is queued on the backend, which transcribes and scores it in the
 * background while the candidate carries on. All results are shown in the final report.
 */
export function useInterviewSession(sessionId: string) {
  const [record, setRecord] = useState<SessionRecord | null>(() => historyStore.get(sessionId));
  const [phase, setPhase] = useState<Phase>("loading");
  const [question, setQuestion] = useState<Question | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  /** Index of the answer just submitted, for a short confirmation on the next question. */
  const [justSaved, setJustSaved] = useState<number | null>(null);
  const [answeredCount, setAnsweredCount] = useState(record?.results.length ?? 0);
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  const loadNext = useCallback(async () => {
    setSubmitError(null);
    setLoadError(null);
    setPhase("loading");
    try {
      const q = await interviewApi.nextQuestion(sessionId);
      if (!alive.current) return;
      setQuestion(q);
      setRecord(historyStore.get(sessionId)); // the question source note may have changed
      if (!q) {
        historyStore.complete(sessionId);
        void interviewApi.endSession?.(sessionId);
      }
      setPhase(q ? "answering" : "done");
    } catch (e) {
      if (!alive.current) return;
      setLoadError(e instanceof Error ? e.message : "Could not load the next question.");
      setPhase("error");
    }
  }, [sessionId]);

  useEffect(() => {
    void loadNext();
  }, [loadNext]);

  const submit = useCallback(
    async (recording: Blob, durationS: number) => {
      if (!question) return false;
      setSubmitError(null);
      setPhase("saving");
      try {
        const job = await submitAnswerForAnalysis(recording, question.text, question.key_points);
        await interviewApi.submitAnswer(sessionId, question.id, recording);
        if (!alive.current) return false;
        historyStore.appendResult(sessionId, {
          question,
          answer_duration_s: durationS,
          answered_at: new Date().toISOString(),
          analysis_job_id: job.job_id,
          analysis_status: "pending",
        });
        setAnsweredCount((n) => Math.max(n, question.index));
        setJustSaved(question.index);
        await loadNext();
        return true;
      } catch (e) {
        if (!alive.current) return false;
        setSubmitError(e instanceof Error ? e.message : "The answer could not be saved.");
        setPhase("answering");
        return false;
      }
    },
    [sessionId, question, loadNext],
  );

  const finishEarly = useCallback(() => {
    historyStore.complete(sessionId);
    void interviewApi.endSession?.(sessionId);
  }, [sessionId]);

  return {
    record, phase, question, loadError, submitError, answeredCount, justSaved,
    isLastQuestion: !!question && question.total !== null && question.index >= question.total,
    submit, loadNext, finishEarly,
  };
}
