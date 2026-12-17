import { useCallback, useEffect, useRef, useState } from "react"; // load React tools for functions, effects, stored values and state
import type { TranscriptionResult } from "../domain/types"; // load the type TranscriptionResult from our own "types" file
import { transcribeRecording } from "../services/transcriptionApi"; // load transcribeRecording from our own "transcriptionApi" file

export type TranscriptionStatus = "idle" | "loading" | "success" | "error"; // the possible states

export interface TranscriptionState { // what is remembered
  status: TranscriptionStatus; // the state now
  result: TranscriptionResult | null; // the text result, or null
  error: string | null; // the error text, or null
} // end of TranscriptionState

const IDLE: TranscriptionState = { status: "idle", result: null, error: null }; // the state at the start

/**
 * ViewModel for speech-to-text of one recorded take. `onText` receives the transcript so the
 * candidate can review and edit it. Results live in memory only.
 */
export function useTranscription(onText: (text: string) => void) { // turns a recording into text
  const [state, setState] = useState<TranscriptionState>(IDLE); // the state now
  const controller = useRef<AbortController | null>(null); // lets us stop the request
  const lastBlob = useRef<Blob | null>(null); // the last recording, for a second try
  const onTextRef = useRef(onText); // the function that receives the text
  onTextRef.current = onText; // always keep the newest one

  useEffect(() => () => controller.current?.abort(), []); // stop the request when the page is left

  const transcribe = useCallback(async (recording: Blob) => { // start speech to text
    controller.current?.abort(); // stop an older request
    const c = new AbortController(); // lets us stop this request
    controller.current = c; // remember it
    lastBlob.current = recording; // remember the recording
    setState({ status: "loading", result: null, error: null }); // show that it is running
    try { // try the steps below and catch any error
      const result = await transcribeRecording(recording, c.signal); // ask the server
      if (c.signal.aborted) return; // ignore a stopped request
      setState({ status: "success", result, error: null }); // show the result
      onTextRef.current(result.transcript); // pass on the text
    } catch (e) { // if something went wrong
      if (c.signal.aborted) return; // ignore a stopped request
      setState({ status: "error", result: null, error: e instanceof Error ? e.message : "Transcription failed." }); // show the error
    } // end of the error handling
  }, []); // end of transcribe; set up only once

  const retry = useCallback(() => { // try again
    if (lastBlob.current) void transcribe(lastBlob.current); // with the same recording
  }, [transcribe]); // end of retry; re-created or re-run when transcribe changes

  const reset = useCallback(() => { // go back to the start
    controller.current?.abort(); // stop the request
    lastBlob.current = null; // forget the recording
    setState(IDLE); // forget the result
  }, []); // end of reset; set up only once

  return { ...state, transcribe, retry, reset }; // what the page can use
} // end of useTranscription function

export type TranscriptionViewModel = ReturnType<typeof useTranscription>; // the type of these values
