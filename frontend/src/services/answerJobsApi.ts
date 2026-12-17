import type { AnswerJob, KeyPoints } from "../domain/types"; // load the types AnswerJob, KeyPoints from our own "types" file
import { ApiError } from "./apiClient"; // load ApiError from our own "apiClient" file
import { API_BASE_URL } from "./config"; // load API_BASE_URL from our own "config" file
import { readDetail } from "./textEmotionApi"; // load readDetail from our own "textEmotionApi" file

const UNREACHABLE = "Could not reach the backend. Check that it is running on port 8000."; // text shown when the server does not answer

function fileNameFor(blob: Blob): string { // choose a file name that fits the recording
  if (blob.type.includes("mp4")) return "answer.mp4"; // Safari records mp4
  if (blob.type.includes("ogg")) return "answer.ogg"; // some browsers record ogg
  return "answer.webm"; // all others record webm
} // end of fileNameFor function

async function fail(res: Response): Promise<never> { // turn a bad reply into an error
  const detail = await readDetail(res); // the error text of the server
  if (res.status >= 500 && !detail) throw new ApiError(UNREACHABLE, res.status); // the server is not running
  throw new ApiError(detail ?? `The server returned ${res.status} ${res.statusText}.`, res.status); // show the error text, or the status number
} // end of fail function

/**
 * Queues a recorded answer on the backend and returns at once. The backend transcribes it,
 * measures delivery, scores it and runs text emotion in the background, in submission order.
 */
export async function submitAnswerForAnalysis(recording: Blob, question: string, keyPoints?: KeyPoints): Promise<AnswerJob> { // send a recorded answer to the server
  const form = new FormData(); // a form to send the file
  form.append("audio", recording, fileNameFor(recording)); // add the recording
  form.append("question", question); // add the question text
  // Generated questions bring their own key points; built-in ones are looked up on the server.
  if (keyPoints) form.append("key_points", JSON.stringify(keyPoints)); // add the key points, if there are any
  let res: Response; // will hold the server's reply
  try { // try the steps below and catch any error
    res = await fetch(`${API_BASE_URL}/analysis/answers`, { method: "POST", body: form }); // send it to the server
  } catch { // if something went wrong
    throw new ApiError(UNREACHABLE); // the server does not answer
  } // end of the error handling
  if (!res.ok) return fail(res); // the server answered with an error
  return (await res.json()) as AnswerJob; // give back the state of the analysis
} // end of submitAnswerForAnalysis function

/** Progress and results of one queued answer. A 404 means the server no longer has it (restarted). */
export async function getAnswerJob(jobId: string, signal?: AbortSignal): Promise<AnswerJob> { // ask the server how far an analysis is
  let res: Response; // will hold the server's reply
  try { // try the steps below and catch any error
    res = await fetch(`${API_BASE_URL}/analysis/answers/${encodeURIComponent(jobId)}`, { signal }); // send the request
  } catch (e) { // if something went wrong
    if (e instanceof DOMException && e.name === "AbortError") throw e; // the request was stopped on purpose
    throw new ApiError(UNREACHABLE); // the server does not answer
  } // end of the error handling
  if (!res.ok) return fail(res); // the server answered with an error
  return (await res.json()) as AnswerJob; // give back the state of the analysis
} // end of getAnswerJob function
