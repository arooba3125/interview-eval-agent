import { useCallback, useEffect, useRef, useState } from "react"; // load React tools for functions, effects, stored values and state
import type { TextEmotionResult } from "../domain/types"; // load the type TextEmotionResult from our own "types" file
import { analyzeTextEmotion } from "../services/textEmotionApi"; // load analyzeTextEmotion from our own "textEmotionApi" file

/** "skipped": the answer was submitted without a transcript, so nothing was sent. */
export type TextEmotionStatus = "idle" | "skipped" | "loading" | "success" | "error"; // the possible states

export interface TextEmotionState { // what is remembered
  status: TextEmotionStatus; // the state now
  result: TextEmotionResult | null; // the emotions, or null
  error: string | null; // the error text, or null
  /** The text that was (or is being) analysed. */
  transcript: string; // the text
} // end of TextEmotionState

const IDLE: TextEmotionState = { status: "idle", result: null, error: null, transcript: "" }; // the state at the start

/**
 * ViewModel for the experimental text emotion analysis of one answer. Results live in
 * memory here; the interview viewmodel saves the result (not the transcript) with the answer.
 */
export function useTextEmotion() { // finds emotions in the wording of an answer
  const [state, setState] = useState<TextEmotionState>(IDLE); // the state now
  const controller = useRef<AbortController | null>(null); // lets us stop the request

  useEffect(() => () => controller.current?.abort(), []); // stop the request when the page is left

  const analyze = useCallback(async (transcript: string) => { // start the analysis
    controller.current?.abort(); // stop an older request
    const text = transcript.trim(); // the text without extra spaces
    if (!text) { // is there no text?
      setState({ ...IDLE, status: "skipped" }); // then skip it
      return; // stop here
    } // end of this if check
    const c = new AbortController(); // lets us stop this request
    controller.current = c; // remember it
    setState({ status: "loading", result: null, error: null, transcript: text }); // show that it is running
    try { // try the steps below and catch any error
      const result = await analyzeTextEmotion(text, c.signal); // ask the server
      if (!c.signal.aborted) setState({ status: "success", result, error: null, transcript: text }); // show the result
    } catch (e) { // if something went wrong
      if (c.signal.aborted) return; // ignore a stopped request
      setState({ // show the error
        status: "error", // the error state
        result: null, // no result
        error: e instanceof Error ? e.message : "Text emotion analysis failed.", // the reason
        transcript: text, // keep the text for a second try
      }); // end of the setState call
    } // end of the error handling
  }, []); // end of analyze; set up only once

  const retry = useCallback(() => void analyze(state.transcript), [analyze, state.transcript]); // try again with the same text

  const reset = useCallback(() => { // go back to the start
    controller.current?.abort(); // stop the request
    setState(IDLE); // forget the result
  }, []); // end of reset; set up only once

  return { ...state, analyze, retry, reset }; // what the page can use
} // end of useTextEmotion function

export type TextEmotionViewModel = ReturnType<typeof useTextEmotion>; // the type of these values
