import type { AnswerScoreResult } from "../domain/types"; // load the type AnswerScoreResult from our own "types" file
import { ApiError } from "./apiClient"; // load ApiError from our own "apiClient" file
import { API_BASE_URL } from "./config"; // load API_BASE_URL from our own "config" file
import { readDetail } from "./textEmotionApi"; // load readDetail from our own "textEmotionApi" file

const UNREACHABLE = "Could not reach the backend for answer scoring. Check that it is running on port 8000."; // text shown when the server does not answer

/** Scores the reviewed transcript against the question's reference key points (local models). */
export async function scoreAnswer(question: string, transcript: string, signal?: AbortSignal): Promise<AnswerScoreResult> { // ask the server to score an answer
  let res: Response; // will hold the server's reply
  try { // try the steps below and catch any error
    res = await fetch(`${API_BASE_URL}/analysis/answer-score`, { // send the request
      method: "POST", // send data to the server
      headers: { "Content-Type": "application/json" }, // the data is JSON (JavaScript Object Notation)
      body: JSON.stringify({ question, transcript }), // the question and the answer as JSON text
      signal, // allows us to stop the request
    }); // end of res
  } catch (e) { // if something went wrong
    if (e instanceof DOMException && e.name === "AbortError") throw e; // the request was stopped on purpose
    throw new ApiError(UNREACHABLE); // the server does not answer
  } // end of the error handling
  if (!res.ok) { // did the server answer with an error?
    const detail = await readDetail(res); // the error text of the server
    if (res.status === 422) throw new ApiError(detail ?? "The answer could not be scored.", 422); // the server could not use the text
    if (res.status === 503) throw new ApiError(detail ?? "The answer-scoring models are not available.", 503); // the model is not ready
    if (res.status >= 500 && !detail) throw new ApiError(UNREACHABLE, res.status); // the server is not running
    throw new ApiError(detail ?? `The server returned ${res.status} ${res.statusText}.`, res.status); // show the error text, or the status number
  } // end of this if check
  return (await res.json()) as AnswerScoreResult; // give back the score
} // end of scoreAnswer function
