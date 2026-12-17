import { useEffect, useRef, useState } from "react"; // load useEffect, useRef, useState from React, the screen-building library
import type { AnswerJob, QuestionResult, SessionRecord } from "../domain/types"; // load the types AnswerJob, QuestionResult, SessionRecord from our own "types" file
import { ApiError } from "../services/apiClient"; // load ApiError from our own "apiClient" file
import { getAnswerJob } from "../services/answerJobsApi"; // load getAnswerJob from our own "answerJobsApi" file
import { historyStore } from "../services/historyStore"; // load historyStore from our own "historyStore" file

const POLL_MS = 1500; // check every 1.5 seconds

/** The stored results of a finished job (what the report needs later, without the transcript text). */
function resultPatch(job: AnswerJob): Partial<QuestionResult> { // choose which results to save
  const noSpeech = job.status === "done" && job.transcription?.speech_detected === false; // is it done, but nothing was said?
  const failed = job.status === "error" || noSpeech; // count that as failed too
  return { // give back these values
    analysis_status: failed ? "error" : "done", // save the new state
    analysis_error: noSpeech // the error text
      ? "No speech was recognised in this recording, so it was not scored." // text when nothing was said
      : failed // did something else fail?
        ? (job.errors.transcription ?? "The answer could not be analysed.") // its reason, or a general text
        : undefined, // no error
    measured_delivery: job.transcription?.delivery ?? null, // how the user spoke
    answer_score: job.answer_score, // the score
    text_emotion: job.text_emotion, // the emotions
  }; // end of the returned result
} // end of resultPatch function

export const isPending = (r: QuestionResult) => r.analysis_status === "pending"; // is this answer still being analysed?

/**
 * Follows the answers of one session that are analysed in the background: polls the backend until
 * every answer is done, saves the results with the session, and keeps the live job (step, queue
 * position, transcript) in memory for display. The transcript text is never written to storage.
 */
export function useAnswerJobs(sessionId: string) { // follows the analysis of all answers
  const [record, setRecord] = useState<SessionRecord | null>(() => historyStore.get(sessionId)); // the saved session
  const [jobs, setJobs] = useState<Record<string, AnswerJob>>({}); // the state of each analysis
  const fetchedOnce = useRef(new Set<string>()); // analyses already read once

  useEffect(() => { // run this code after the screen updates
    let stopped = false; // becomes true when the page is left
    let timer: ReturnType<typeof setTimeout> | undefined; // the next planned check
    const controller = new AbortController(); // lets us stop requests

    async function tick() { // one round of checking
      const current = historyStore.get(sessionId); // the saved session now
      if (stopped) return; // stop when the page was left
      setRecord(current); // show the newest data
      const due = (current?.results ?? []).filter( // the answers to check
        (r) => r.analysis_job_id && (isPending(r) || !fetchedOnce.current.has(r.analysis_job_id)), // still running, or never read
      ); // end of due
      await Promise.all( // ask for all at once
        due.map(async (r) => { // go through them
          const id = r.analysis_job_id!; // the id of the analysis
          try { // try the steps below and catch any error
            const job = await getAnswerJob(id, controller.signal); // ask the server
            fetchedOnce.current.add(id); // remember that it was read
            if (stopped) return; // stop when the page was left
            setJobs((js) => ({ ...js, [id]: job })); // keep the new state
            if (isPending(r) && (job.status === "done" || job.status === "error")) { // was it running, and is it finished now?
              historyStore.updateResult(sessionId, r.question.id, resultPatch(job)); // save its results
            } // end of this if check
          } catch (e) { // if something went wrong
            if (e instanceof DOMException && e.name === "AbortError") return; // the request was stopped on purpose
            if (e instanceof ApiError && e.status === 404) { // the server does not know this analysis
              fetchedOnce.current.add(id); // do not ask again
              if (isPending(r)) { // was it still running?
                historyStore.updateResult(sessionId, r.question.id, { // save that it is lost
                  analysis_status: "lost", // the new state
                  analysis_error: "The server was restarted before this answer was analysed.", // the reason
                }); // end of the historyStore.updateResult call
              } // end of this if check
            } // end of this if check
            // Other errors (backend briefly unreachable): try again on the next tick.
          } // end of the error handling
        }), // end of this list
      ); // end of the Promise.all call
      if (stopped) return; // stop when the page was left
      const after = historyStore.get(sessionId); // read the session again
      setRecord(after); // show the newest data
      // Keep polling while answers are pending; the interview page also adds new ones.
      timer = setTimeout(() => void tick(), POLL_MS); // plan the next check
    } // end of tick function

    void tick(); // start the first check
    return () => { // when the page is left
      stopped = true; // stop checking
      controller.abort(); // stop running requests
      if (timer) clearTimeout(timer); // cancel the planned check
    }; // end of the returned result
  }, [sessionId]); // end of this effect; re-created or re-run when sessionId changes

  const results = record?.results ?? []; // all answers so far
  const pending = results.filter(isPending).length; // how many are still running
  return { // give back these values
    record, // the session
    results, // all answers
    jobs, // the state of each analysis
    pending, // number still running
    ready: results.length - pending, // number finished
    transcriptFor: (r: QuestionResult): string | undefined => // get the spoken text of an answer
      r.analysis_job_id ? jobs[r.analysis_job_id]?.transcription?.transcript : undefined, // if it is known
    jobFor: (r: QuestionResult): AnswerJob | undefined => (r.analysis_job_id ? jobs[r.analysis_job_id] : undefined), // get the analysis of an answer
  }; // end of the returned result
} // end of useAnswerJobs function
