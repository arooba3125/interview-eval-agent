import type { KeyPointScore, PointExplanation } from "../domain/types"; // load the types KeyPointScore, PointExplanation from our own "types" file
import { ApiError } from "./apiClient"; // load ApiError from our own "apiClient" file
import { API_BASE_URL } from "./config"; // load API_BASE_URL from our own "config" file
import { readDetail } from "./textEmotionApi"; // load readDetail from our own "textEmotionApi" file

/** Asks the local scoring model which quoted words led to its decision about a key point. */
export async function explainPoint(p: KeyPointScore, signal?: AbortSignal): Promise<PointExplanation> { // ask why a key point was decided this way
  let res: Response; // will hold the server's reply
  try { // try the steps below and catch any error
    res = await fetch(`${API_BASE_URL}/analysis/explain-point`, { // send the request
      method: "POST", // send data to the server
      headers: { "Content-Type": "application/json" }, // the data is JSON (JavaScript Object Notation)
      body: JSON.stringify({ passage: p.evidence, point: p.text, conflict: p.conflict }), // the sentence, the key point and the decision
      signal, // allows us to stop the request
    }); // end of res
  } catch (e) { // if something went wrong
    if (e instanceof DOMException && e.name === "AbortError") throw e; // the request was stopped on purpose
    throw new ApiError("Could not reach the backend. Check that it is running on port 8000."); // the server does not answer
  } // end of the error handling
  if (!res.ok) throw new ApiError((await readDetail(res)) ?? "The explanation could not be made.", res.status); // the server answered with an error
  return (await res.json()) as PointExplanation; // give back the explanation
} // end of explainPoint function
