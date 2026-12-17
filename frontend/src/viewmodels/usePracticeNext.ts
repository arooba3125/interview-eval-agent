import { useMemo } from "react"; // load useMemo from React, the screen-building library
import { hasAnalysedAnswers, recommend, type Recommendation } from "../domain/recommendations"; // load hasAnalysedAnswers, recommend, Recommendation from our own "recommendations" file
import type { SessionRecord } from "../domain/types"; // load the type SessionRecord from our own "types" file
import { useRetryQuestion } from "./useRetryQuestion"; // load useRetryQuestion from our own "useRetryQuestion" file

/** ViewModel for "Practise this next": suggestions from the given sessions and starting one of them. */
export function usePracticeNext(records: SessionRecord[]) { // runs the "Practise this next" part
  const { canRetry, retry, error } = useRetryQuestion(); // the functions for repeating a question
  const recommendations = useMemo(() => recommend(records), [records]); // make the advice list
  const hasAnswers = useMemo(() => hasAnalysedAnswers(records), [records]); // is there any answer to use?

  /** Opens the suggested question as a new one-question session and returns its id. */
  const start = (r: Recommendation): Promise<string | null> => // start one advice
    r.retry ? retry(r.retry.record, r.retry.question) : Promise.resolve(null); // repeat its question, if it has one

  return { recommendations, hasAnswers, canRetry, start, error }; // what the page can use
} // end of usePracticeNext function
