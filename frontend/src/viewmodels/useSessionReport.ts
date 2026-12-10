import { useMemo } from "react";
import { deliveryOverview } from "../domain/scoring";
import { useAnswerJobs } from "./useAnswerJobs";

/**
 * ViewModel for the final report: the answers of this session with their live results
 * (measured delivery, answer score, text emotion). Answers still being analysed in the
 * background are followed until they are ready, so the report fills in as results arrive.
 */
export function useSessionReport(sessionId: string) {
  const jobs = useAnswerJobs(sessionId);
  const { record, results } = jobs;
  const finished = useMemo(() => results.filter((r) => r.analysis_status !== "pending"), [results]);
  const delivery = useMemo(() => deliveryOverview(finished), [finished]);
  return {
    status: record ? ("ready" as const) : ("not-found" as const),
    record,
    results,
    delivery,
    pending: jobs.pending,
    ready: jobs.ready,
    jobFor: jobs.jobFor,
    transcriptFor: jobs.transcriptFor,
    totalQuestions: results[0]?.question.total ?? null,
  };
}
