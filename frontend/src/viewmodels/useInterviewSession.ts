import { useCallback, useEffect, useRef, useState } from "react";
import { interviewApi } from "../services/interviewApi";
import { historyStore } from "../services/historyStore";
import { submitAnswerForAnalysis } from "../services/answerJobsApi";
import type { Question, SessionRecord } from "../domain/types";

/**
 * "saving": the recording is being handed to the backend (a second or two, no analysis yet).
 * "considering": waiting for that answer's analysis, to see if there is a follow-up to ask.
 */
export type Phase = "loading" | "answering" | "saving" | "considering" | "done" | "error";

/** Longest wait for a follow-up. A two-minute answer takes about 13 s to analyse on a laptop CPU. */
const FOLLOW_UP_WAIT_MS = 25_000;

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
  const followUp = useRef<AbortController | null>(null);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      followUp.current?.abort();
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

  /** Gives the interviewer a moment to find a follow-up to the answer; it then comes up as the next question. */
  const considerFollowUp = useCallback(
    async (answered: Question, jobId: string) => {
      const session = historyStore.get(sessionId)?.session;
      if (!interviewApi.prepareFollowUp || !session?.follow_ups || answered.follow_up_to) return;
      setPhase("considering");
      const controller = new AbortController();
      followUp.current = controller;
      const timer = setTimeout(() => controller.abort(), FOLLOW_UP_WAIT_MS);
      await interviewApi.prepareFollowUp(sessionId, answered, jobId, controller.signal);
      clearTimeout(timer);
      followUp.current = null;
    },
    [sessionId],
  );
  const skipFollowUp = useCallback(() => followUp.current?.abort(), []);

  const submit = useCallback(
    /** `onSaved` runs once the answer is safe, before the next question: the recording can be dropped. */
    async (recording: Blob, durationS: number, onSaved: () => void) => {
      if (!question) return;
      setSubmitError(null);
      setPhase("saving");
      try {
        // A follow-up can be unclear on its own ("What else matters here?"), so it is scored with its question.
        const asked = question.follow_up_to ? `${question.follow_up_to} ${question.text}`.slice(0, 1000) : question.text;
        const job = await submitAnswerForAnalysis(recording, asked, question.key_points);
        await interviewApi.submitAnswer(sessionId, question.id, recording);
        if (!alive.current) return;
        historyStore.appendResult(sessionId, {
          question,
          answer_duration_s: durationS,
          answered_at: new Date().toISOString(),
          analysis_job_id: job.job_id,
          analysis_status: "pending",
        });
        setAnsweredCount((n) => Math.max(n, question.index));
        setJustSaved(question.index);
        onSaved();
        await considerFollowUp(question, job.job_id);
        if (!alive.current) return;
        await loadNext();
      } catch (e) {
        if (!alive.current) return;
        setSubmitError(e instanceof Error ? e.message : "The answer could not be saved.");
        setPhase("answering");
      }
    },
    [sessionId, question, loadNext, considerFollowUp],
  );

  const finishEarly = useCallback(() => {
    followUp.current?.abort();
    historyStore.complete(sessionId);
    void interviewApi.endSession?.(sessionId);
  }, [sessionId]);

  return {
    record, phase, question, loadError, submitError, answeredCount, justSaved,
    isLastQuestion: !!question && question.total !== null && question.index >= question.total,
    submit, loadNext, finishEarly, skipFollowUp,
  };
}
