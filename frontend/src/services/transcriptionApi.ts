import type { TranscriptionResult } from "../domain/types"; // load the type TranscriptionResult from our own "types" file
import { ApiError } from "./apiClient"; // load ApiError from our own "apiClient" file
import { API_BASE_URL } from "./config"; // load API_BASE_URL from our own "config" file
import { readDetail } from "./textEmotionApi"; // load readDetail from our own "textEmotionApi" file

const UNREACHABLE = "Could not reach the backend for speech-to-text. Check that it is running on port 8000."; // text shown when the server does not answer

function fileNameFor(blob: Blob): string { // choose a file name that fits the recording
  if (blob.type.includes("mp4")) return "answer.mp4"; // Safari records mp4
  if (blob.type.includes("ogg")) return "answer.ogg"; // some browsers record ogg
  return "answer.webm"; // all others record webm
} // end of fileNameFor function

/**
 * Sends the existing answer recording to the backend's local Whisper model. Like the text
 * emotion call, it always runs live; the transcript text is never stored in the history.
 */
export async function transcribeRecording(recording: Blob, signal?: AbortSignal): Promise<TranscriptionResult> { // send a recording and get the text
  const form = new FormData(); // a form to send the file
  form.append("audio", recording, fileNameFor(recording)); // add the recording
  let res: Response; // will hold the server's reply
  try { // try the steps below and catch any error
    res = await fetch(`${API_BASE_URL}/analysis/transcribe`, { method: "POST", body: form, signal }); // send it to the server
  } catch (e) { // if something went wrong
    if (e instanceof DOMException && e.name === "AbortError") throw e; // the request was stopped on purpose
    throw new ApiError(UNREACHABLE); // the server does not answer
  } // end of the error handling
  if (!res.ok) { // did the server answer with an error?
    const detail = await readDetail(res); // the error text of the server
    if (res.status === 413) throw new ApiError(detail ?? "The recording is too large to transcribe.", 413); // the file is too large
    if (res.status === 422) throw new ApiError(detail ?? "The recording could not be read as audio.", 422); // the file could not be read
    if (res.status === 503) throw new ApiError(detail ?? "The speech-to-text model is not available.", 503); // the model is not ready
    if (res.status >= 500 && !detail) throw new ApiError(UNREACHABLE, res.status); // the server is not running
    throw new ApiError(detail ?? `The server returned ${res.status} ${res.statusText}.`, res.status); // show the error text, or the status number
  } // end of this if check
  return (await res.json()) as TranscriptionResult; // give back the text
} // end of transcribeRecording function
