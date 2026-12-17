import { useCallback, useEffect, useRef, useState } from "react"; // load React tools for functions, effects, stored values and state
import type { AnswerScoreResult } from "../domain/types"; // load the type AnswerScoreResult from our own "types" file
import { scoreAnswer } from "../services/answerScoreApi"; // load scoreAnswer from our own "answerScoreApi" file

/** "skipped": the answer was submitted without a transcript, so nothing was sent. */
export type AnswerScoreStatus = "idle" | "skipped" | "loading" | "success" | "error"; // the possible states

export interface AnswerScoreState { // what is remembered
  status: AnswerScoreStatus; // the state now
  result: AnswerScoreResult | null; // the score, or null
  error: string | null; // the error text, or null
} // end of AnswerScoreState

const IDLE: AnswerScoreState = { status: "idle", result: null, error: null }; // the state at the start

/** ViewModel for scoring one answer's content. The interview viewmodel saves the result. */
export function useAnswerScore() { // scores the content of an answer
  const [state, setState] = useState<AnswerScoreState>(IDLE); // the state now
  const [input, setInput] = useState({ question: "", transcript: "" }); // the last question and text
  const controller = useRef<AbortController | null>(null); // lets us stop the request

  useEffect(() => () => controller.current?.abort(), []); // stop the request when the page is left

  const analyze = useCallback(async (question: string, transcript: string) => { // start the scoring
    controller.current?.abort(); // stop an older request
    const text = transcript.trim(); // the text without extra spaces
    setInput({ question, transcript: text }); // remember it for a second try
    if (!text) { // is there no text?
      setState({ ...IDLE, status: "skipped" }); // then skip it
      return; // stop here
    } // end of this if check
    const c = new AbortController(); // lets us stop this request
    controller.current = c; // remember it
    setState({ status: "loading", result: null, error: null }); // show that it is running
    try { // try the steps below and catch any error
      const result = await scoreAnswer(question, text, c.signal); // ask the server
      if (!c.signal.aborted) setState({ status: "success", result, error: null }); // show the result
    } catch (e) { // if something went wrong
      if (c.signal.aborted) return; // ignore a stopped request
      setState({ status: "error", result: null, error: e instanceof Error ? e.message : "Answer scoring failed." }); // show the error
    } // end of the error handling
  }, []); // end of analyze; set up only once

  const retry = useCallback(() => void analyze(input.question, input.transcript), [analyze, input]); // try again with the same text

  const reset = useCallback(() => { // go back to the start
    controller.current?.abort(); // stop the request
    setState(IDLE); // forget the result
  }, []); // end of reset; set up only once

  return { ...state, analyze, retry, reset }; // what the page can use
} // end of useAnswerScore function

export type AnswerScoreViewModel = ReturnType<typeof useAnswerScore>; // the type of these values
