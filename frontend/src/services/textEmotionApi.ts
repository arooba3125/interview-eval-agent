import type { TextEmotionResult } from "../domain/types"; // load the type TextEmotionResult from our own "types" file
import { ApiError } from "./apiClient"; // load ApiError from our own "apiClient" file
import { API_BASE_URL } from "./config"; // load API_BASE_URL from our own "config" file

/** Same limit as the backend's TextEmotionRequest schema. */
export const MAX_TRANSCRIPT_CHARS = 20_000; // the longest text allowed: 20,000 letters

const UNREACHABLE = "Could not reach the backend for text emotion analysis. Check that it is running on port 8000."; // text shown when the server does not answer

/** FastAPI error `detail` as one sentence, or null when the response has no JSON body. */
export async function readDetail(res: Response): Promise<string | null> { // read the error text of a reply
  try { // try the steps below and catch any error
    const body = (await res.json()) as { detail?: unknown }; // read it as JSON
    if (typeof body.detail === "string") return body.detail; // is it a simple text?
    if (Array.isArray(body.detail)) { // is it a list of problems?
      return body.detail.map((d) => (d && typeof d === "object" && "msg" in d ? String(d.msg) : "")).join(" ").trim() || null; // join them into one sentence
    } // end of this if check
  } catch { // if something went wrong
    /* no JSON body */
  } // end of the error handling
  return null; // give back nothing
} // end of readDetail function

/**
 * Live call to the backend's experimental text emotion model. The transcript text is not stored.
 */
export async function analyzeTextEmotion(transcript: string, signal?: AbortSignal): Promise<TextEmotionResult> { // ask the server for the emotions in a text
  let res: Response; // will hold the server's reply
  try { // try the steps below and catch any error
    res = await fetch(`${API_BASE_URL}/analysis/text-emotion`, { // send the request
      method: "POST", // send data to the server
      headers: { "Content-Type": "application/json" }, // the data is JSON (JavaScript Object Notation)
      body: JSON.stringify({ transcript }), // the text as JSON
      signal, // allows us to stop the request
    }); // end of res
  } catch (e) { // if something went wrong
    if (e instanceof DOMException && e.name === "AbortError") throw e; // the request was stopped on purpose
    throw new ApiError(UNREACHABLE); // the server does not answer
  } // end of the error handling
  if (!res.ok) { // did the server answer with an error?
    const detail = await readDetail(res); // the error text of the server
    if (res.status === 422) throw new ApiError(detail ?? "The transcript could not be analysed.", 422); // the server could not use the text
    if (res.status === 503) throw new ApiError(detail ?? "The text emotion model is not available.", 503); // the model is not ready
    // The dev proxy answers 5xx without a FastAPI body when the backend is down.
    if (res.status >= 500 && !detail) throw new ApiError(UNREACHABLE, res.status); // the server is not running
    throw new ApiError(detail ?? `The server returned ${res.status} ${res.statusText}.`, res.status); // show the error text, or the status number
  } // end of this if check
  return (await res.json()) as TextEmotionResult; // give back the emotions
} // end of analyzeTextEmotion function
