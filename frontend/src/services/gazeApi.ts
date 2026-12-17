import type { GazeResult } from "../domain/types"; // load the type GazeResult from our own "types" file
import { ApiError } from "./apiClient"; // load ApiError from our own "apiClient" file
import { API_BASE_URL } from "./config"; // load API_BASE_URL from our own "config" file
import { readDetail } from "./textEmotionApi"; // load readDetail from our own "textEmotionApi" file

const UNREACHABLE = "Could not reach the backend for gaze estimation. Check that it is running on port 8000."; // text shown when the server does not answer

/**
 * Sends a few camera frames to the backend's local gaze model. Frames are analysed in memory
 * and discarded; only the direction estimate comes back. Never stored.
 */
export async function estimateGaze(frames: Blob[], signal?: AbortSignal): Promise<GazeResult> { // send camera pictures and get the eye direction
  const form = new FormData(); // a form to send the pictures
  frames.forEach((f, i) => form.append("frames", f, `frame-${i}.jpg`)); // add every picture
  let res: Response; // will hold the server's reply
  try { // try the steps below and catch any error
    res = await fetch(`${API_BASE_URL}/analysis/gaze`, { method: "POST", body: form, signal }); // send them to the server
  } catch (e) { // if something went wrong
    if (e instanceof DOMException && e.name === "AbortError") throw e; // the request was stopped on purpose
    throw new ApiError(UNREACHABLE); // the server does not answer
  } // end of the error handling
  if (!res.ok) { // did the server answer with an error?
    const detail = await readDetail(res); // the error text of the server
    if (res.status === 503) throw new ApiError(detail ?? "The gaze model is not available.", 503); // the model is not ready
    if (res.status >= 500 && !detail) throw new ApiError(UNREACHABLE, res.status); // the server is not running
    throw new ApiError(detail ?? `The server returned ${res.status} ${res.statusText}.`, res.status); // show the error text, or the status number
  } // end of this if check
  return (await res.json()) as GazeResult; // give back the eye direction
} // end of estimateGaze function
