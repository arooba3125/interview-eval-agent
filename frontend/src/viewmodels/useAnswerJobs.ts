import { useEffect, useRef, useState } from "react";
import type { AnswerJob, QuestionResult, SessionRecord } from "../domain/types";
import { ApiError } from "../services/apiClient";
import { getAnswerJob } from "../services/answerJobsApi";
import { historyStore } from "../services/historyStore";

const POLL_MS = 1500;

/** The stored results of a finished job (what the report needs later, without the transcript text). */
function resultPatch(job: AnswerJob): Partial<QuestionResult> {
  const noSpeech = job.status === "done" && job.transcription?.speech_detected === false;
  const failed = job.status === "error" || noSpeech;
  return {
    analysis_status: failed ? "error" : "done",
    analysis_error: noSpeech
      ? "No speech was recognised in this recording, so it was not scored."
      : failed
        ? (job.errors.transcription ?? "The answer could not be analysed.")
        : undefined,
    measured_delivery: job.transcription?.delivery ?? null,
    answer_score: job.answer_score,
    text_emotion: job.text_emotion,
  };
}

export const isPending = (r: QuestionResult) => r.analysis_status === "pending";

/**
 * Follows the answers of one session that are analysed in the background: polls the backend until
 * every answer is done, saves the results with the session, and keeps the live job (step, queue
 * position, transcript) in memory for display. The transcript text is never written to storage.
 */
export function useAnswerJobs(sessionId: string) {
  const [record, setRecord] = useState<SessionRecord | null>(() => historyStore.get(sessionId));
  const [jobs, setJobs] = useState<Record<string, AnswerJob>>({});
  const fetchedOnce = useRef(new Set<string>());

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const controller = new AbortController();

    async function tick() {
      const current = historyStore.get(sessionId);
      if (stopped) return;
      setRecord(current);
      const due = (current?.results ?? []).filter(
        (r) => r.analysis_job_id && (isPending(r) || !fetchedOnce.current.has(r.analysis_job_id)),
      );
      await Promise.all(
        due.map(async (r) => {
          const id = r.analysis_job_id!;
          try {
            const job = await getAnswerJob(id, controller.signal);
            fetchedOnce.current.add(id);
            if (stopped) return;
            setJobs((js) => ({ ...js, [id]: job }));
            if (isPending(r) && (job.status === "done" || job.status === "error")) {
              historyStore.updateResult(sessionId, r.question.id, resultPatch(job));
            }
          } catch (e) {
            if (e instanceof DOMException && e.name === "AbortError") return;
            if (e instanceof ApiError && e.status === 404) {
              fetchedOnce.current.add(id);
              if (isPending(r)) {
                historyStore.updateResult(sessionId, r.question.id, {
                  analysis_status: "lost",
                  analysis_error: "The server was restarted before this answer was analysed.",
                });
              }
            }
            // Other errors (backend briefly unreachable): try again on the next tick.
          }
        }),
      );
      if (stopped) return;
      const after = historyStore.get(sessionId);
      setRecord(after);
      // Keep polling while answers are pending; the interview page also adds new ones.
      timer = setTimeout(() => void tick(), POLL_MS);
    }

    void tick();
    return () => {
      stopped = true;
      controller.abort();
      if (timer) clearTimeout(timer);
    };
  }, [sessionId]);

  const results = record?.results ?? [];
  const pending = results.filter(isPending).length;
  return {
    record,
    results,
    jobs,
    pending,
    ready: results.length - pending,
    transcriptFor: (r: QuestionResult): string | undefined =>
      r.analysis_job_id ? jobs[r.analysis_job_id]?.transcription?.transcript : undefined,
    jobFor: (r: QuestionResult): AnswerJob | undefined => (r.analysis_job_id ? jobs[r.analysis_job_id] : undefined),
  };
}
