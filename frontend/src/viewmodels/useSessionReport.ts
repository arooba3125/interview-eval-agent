import { useMemo } from "react"; // load useMemo from React, the screen-building library
import { compareWithPrevious } from "../domain/progress"; // load compareWithPrevious from our own "progress" file
import { deliveryOverview } from "../domain/scoring"; // load deliveryOverview from our own "scoring" file
import { historyStore } from "../services/historyStore"; // load historyStore from our own "historyStore" file
import { useAnswerJobs } from "./useAnswerJobs"; // load useAnswerJobs from our own "useAnswerJobs" file

/**
 * ViewModel for the final report: the answers of this session with their live results
 * (measured delivery, answer score, text emotion). Answers still being analysed in the
 * background are followed until they are ready, so the report fills in as results arrive.
 */
export function useSessionReport(sessionId: string) { // everything the report page needs
  const jobs = useAnswerJobs(sessionId); // follow the analysis of all answers
  const { record, results } = jobs; // the session and its answers
  const finished = useMemo(() => results.filter((r) => r.analysis_status !== "pending"), [results]); // only finished answers
  const delivery = useMemo(() => deliveryOverview(finished), [finished]); // the summary of how the user spoke
  // Every saved session, read again whenever another answer of this one is ready.
  const allRecords = useMemo(() => historyStore.list(), [finished]); // eslint-disable-line react-hooks/exhaustive-deps
  const comparisons = useMemo( // compare with earlier tries
    () => new Map(finished.map((r) => [r.question.id, compareWithPrevious(allRecords, r)])), // one comparison for each question
    [finished, allRecords], // calculate again when these change
  ); // end of comparisons
  return { // give back these values
    comparisonFor: (questionId: string) => comparisons.get(questionId) ?? null, // get the comparison of a question
    status: record ? ("ready" as const) : ("not-found" as const), // was the session found?
    record, // the session
    allRecords, // all saved sessions
    results, // all answers
    delivery, // the summary of how the user spoke
    pending: jobs.pending, // number still running
    ready: jobs.ready, // number finished
    jobFor: jobs.jobFor, // get the analysis of an answer
    transcriptFor: jobs.transcriptFor, // get the spoken text of an answer
    totalQuestions: results[0]?.question.total ?? null, // the number of questions, if it is fixed
  }; // end of the returned result
} // end of useSessionReport function
