import { useCallback, useEffect, useRef, useState } from "react"; // load React tools for functions, effects, stored values and state
import { interviewApi } from "../services/interviewApi"; // load interviewApi from our own "interviewApi" file
import { historyStore } from "../services/historyStore"; // load historyStore from our own "historyStore" file
import { submitAnswerForAnalysis } from "../services/answerJobsApi"; // load submitAnswerForAnalysis from our own "answerJobsApi" file
import type { Question, SessionRecord } from "../domain/types"; // load the types Question, SessionRecord from our own "types" file

/**
 * "saving": the recording is being handed to the backend (a second or two, no analysis yet).
 * "considering": waiting for that answer's analysis, to see if there is a follow-up to ask.
 */
export type Phase = "loading" | "answering" | "saving" | "considering" | "done" | "error"; // the steps of the interview page

/** Longest wait for a follow-up. A two-minute answer takes about 13 s to analyse on a laptop CPU. */
const FOLLOW_UP_WAIT_MS = 25_000; // wait at most 25 seconds

/**
 * ViewModel for the interview loop: question -> record -> submit -> next question.
 * Each submitted answer is queued on the backend, which transcribes and scores it in the
 * background while the candidate carries on. All results are shown in the final report.
 */
export function useInterviewSession(sessionId: string) { // runs the interview from question to question
  const [record, setRecord] = useState<SessionRecord | null>(() => historyStore.get(sessionId)); // the saved session
  const [phase, setPhase] = useState<Phase>("loading"); // the step now
  const [question, setQuestion] = useState<Question | null>(null); // the question now
  const [loadError, setLoadError] = useState<string | null>(null); // error while loading a question
  const [submitError, setSubmitError] = useState<string | null>(null); // error while sending an answer
  /** Index of the answer just submitted, for a short confirmation on the next question. */
  const [justSaved, setJustSaved] = useState<number | null>(null); // the number of the answer just saved
  const [answeredCount, setAnsweredCount] = useState(record?.results.length ?? 0); // how many are answered
  const alive = useRef(true); // is the page still open?
  const followUp = useRef<AbortController | null>(null); // lets us stop waiting for a follow-up
  useEffect(() => { // run this code after the screen updates
    alive.current = true; // the page is open
    return () => { // when the page is left
      alive.current = false; // remember that
      followUp.current?.abort(); // stop waiting
    }; // end of the returned result
  }, []); // end of this effect; set up only once

  const loadNext = useCallback(async () => { // get the next question
    setSubmitError(null); // remove old errors
    setLoadError(null); // remove old errors
    setPhase("loading"); // show that it is loading
    try { // try the steps below and catch any error
      const q = await interviewApi.nextQuestion(sessionId); // ask for the question
      if (!alive.current) return; // stop when the page was left
      setQuestion(q); // show the question
      setRecord(historyStore.get(sessionId)); // the question source note may have changed
      if (!q) { // are there no more questions?
        historyStore.complete(sessionId); // mark the session as finished
        void interviewApi.endSession?.(sessionId); // end it
      } // end of this if check
      setPhase(q ? "answering" : "done"); // answer it, or the interview is over
    } catch (e) { // if something went wrong
      if (!alive.current) return; // stop when the page was left
      setLoadError(e instanceof Error ? e.message : "Could not load the next question."); // show the error
      setPhase("error"); // show the error state
    } // end of the error handling
  }, [sessionId]); // end of loadNext; re-created or re-run when sessionId changes

  useEffect(() => { // run this code after the screen updates
    void loadNext(); // load the first question
  }, [loadNext]); // end of this effect; re-created or re-run when loadNext changes

  /** Gives the interviewer a moment to find a follow-up to the answer; it then comes up as the next question. */
  const considerFollowUp = useCallback( // wait for a follow-up question
    async (answered: Question, jobId: string) => { // gets the question and the analysis id
      const session = historyStore.get(sessionId)?.session; // the saved session
      if (!interviewApi.prepareFollowUp || !session?.follow_ups || answered.follow_up_to) return; // stop if follow-ups are not wanted
      setPhase("considering"); // show that the interviewer is thinking
      const controller = new AbortController(); // lets us stop waiting
      followUp.current = controller; // remember it
      const timer = setTimeout(() => controller.abort(), FOLLOW_UP_WAIT_MS); // stop after 25 seconds
      await interviewApi.prepareFollowUp(sessionId, answered, jobId, controller.signal); // try to add a follow-up
      clearTimeout(timer); // cancel the time limit
      followUp.current = null; // the waiting is over
    }, // end of this small function
    [sessionId], // make it new only when the session changes
  ); // end of considerFollowUp
  const skipFollowUp = useCallback(() => followUp.current?.abort(), []); // the user does not want to wait

  const submit = useCallback( // send an answer
    /** `onSaved` runs once the answer is safe, before the next question: the recording can be dropped. */
    async (recording: Blob, durationS: number, onSaved: () => void) => { // gets the recording and its length
      if (!question) return; // stop if there is no question
      setSubmitError(null); // remove the old error
      setPhase("saving"); // show that it is being saved
      try { // try the steps below and catch any error
        // A follow-up can be unclear on its own ("What else matters here?"), so it is scored with its question.
        const asked = question.follow_up_to ? `${question.follow_up_to} ${question.text}`.slice(0, 1000) : question.text; // the question text; a follow-up gets its first question too
        const job = await submitAnswerForAnalysis(recording, asked, question.key_points); // send it for analysis
        await interviewApi.submitAnswer(sessionId, question.id, recording); // mark the question as answered
        if (!alive.current) return; // stop when the page was left
        historyStore.appendResult(sessionId, { // save the answer in the history
          question, // the question
          answer_duration_s: durationS, // the length of the answer
          answered_at: new Date().toISOString(), // the time now
          analysis_job_id: job.job_id, // the id of the analysis
          analysis_status: "pending", // the results come later
        }); // end of the historyStore.appendResult call
        setAnsweredCount((n) => Math.max(n, question.index)); // count the answer
        setJustSaved(question.index); // show "answer saved"
        onSaved(); // the recording can be deleted
        await considerFollowUp(question, job.job_id); // maybe ask a follow-up
        if (!alive.current) return; // stop when the page was left
        await loadNext(); // go to the next question
      } catch (e) { // if something went wrong
        if (!alive.current) return; // stop when the page was left
        setSubmitError(e instanceof Error ? e.message : "The answer could not be saved."); // show the error
        setPhase("answering"); // let the user try again
      } // end of the error handling
    }, // end of this small function
    [sessionId, question, loadNext, considerFollowUp], // make it new only when these change
  ); // end of submit

  const finishEarly = useCallback(() => { // the user ends the interview
    followUp.current?.abort(); // stop waiting
    historyStore.complete(sessionId); // mark the session as finished
    void interviewApi.endSession?.(sessionId); // end it
  }, [sessionId]); // end of finishEarly; re-created or re-run when sessionId changes

  return { // give back these values
    record, phase, question, loadError, submitError, answeredCount, justSaved, // the data for the page
    isLastQuestion: !!question && question.total !== null && question.index >= question.total, // is this the last question?
    submit, loadNext, finishEarly, skipFollowUp, // the functions for the page
  }; // end of the returned result
} // end of useInterviewSession function
