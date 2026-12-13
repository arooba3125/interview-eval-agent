import { useMemo } from "react";
import { hasAnalysedAnswers, recommend, type Recommendation } from "../domain/recommendations";
import type { SessionRecord } from "../domain/types";
import { useRetryQuestion } from "./useRetryQuestion";

/** ViewModel for "Practise this next": suggestions from the given sessions and starting one of them. */
export function usePracticeNext(records: SessionRecord[]) {
  const { canRetry, retry, error } = useRetryQuestion();
  const recommendations = useMemo(() => recommend(records), [records]);
  const hasAnswers = useMemo(() => hasAnalysedAnswers(records), [records]);

  /** Opens the suggested question as a new one-question session and returns its id. */
  const start = (r: Recommendation): Promise<string | null> =>
    r.retry ? retry(r.retry.record, r.retry.question) : Promise.resolve(null);

  return { recommendations, hasAnswers, canRetry, start, error };
}
