import { useCallback, useState } from "react"; // load useCallback, useState from React, the screen-building library
import type { Question, SessionRecord } from "../domain/types"; // load the types Question, SessionRecord from our own "types" file
import { historyStore } from "../services/historyStore"; // load historyStore from our own "historyStore" file
import { interviewApi } from "../services/interviewApi"; // load interviewApi from our own "interviewApi" file

/** ViewModel for answering one question of a report again, with the same camera and consent choices. */
export function useRetryQuestion() { // repeats one question of a report
  const [error, setError] = useState<string | null>(null); // the error text

  const retry = useCallback(async (record: SessionRecord, question: Question): Promise<string | null> => { // start the repeat
    if (!interviewApi.createRetry) return null; // stop if it is not possible
    setError(null); // remove the old error
    try { // try the steps below and catch any error
      const session = await interviewApi.createRetry(record.session, question); // make a session with one question
      historyStore.save({ // save it
        session, // the session
        camera_enabled: record.camera_enabled, // the same camera choice
        started_at: new Date().toISOString(), // the start time is now
        completed_at: null, // not finished yet
        results: [], // no answers yet
      }); // end of the historyStore.save call
      return session.id; // give back its id
    } catch (e) { // if something went wrong
      setError(e instanceof Error ? e.message : "The question could not be opened again."); // show the error
      return null; // give back nothing
    } // end of the error handling
  }, []); // end of retry; set up only once

  return { canRetry: !!interviewApi.createRetry, retry, error }; // what the page can use
} // end of useRetryQuestion function
