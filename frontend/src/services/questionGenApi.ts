import type { Interviewer, KeyPoints } from "../domain/types"; // load the types Interviewer, KeyPoints from our own "types" file
import { ApiError } from "./apiClient"; // load ApiError from our own "apiClient" file
import { API_BASE_URL } from "./config"; // load API_BASE_URL from our own "config" file
import { readDetail } from "./textEmotionApi"; // load readDetail from our own "textEmotionApi" file

const UNREACHABLE = "Could not reach the backend. Check that it is running on port 8000."; // text shown when the server does not answer

export interface GeneratorStatus { // tells if Gemini can be used
  available: boolean; // is it ready?
  model: string; // the name of the model
  notice: string; // a note for the user
} // end of GeneratorStatus

export interface GeneratedQuestion { // one question written by Gemini
  text: string; // its text
  topic: string; // its topic
  kind: "technical" | "behavioural"; // its kind
  reason: string; // why it was chosen
  key_points: KeyPoints; // its key points
} // end of GeneratedQuestion

async function call<T>(path: string, init?: RequestInit): Promise<T> { // helper for all requests; T is the type of the reply
  let res: Response; // will hold the server's reply
  try { // try the steps below and catch any error
    res = await fetch(`${API_BASE_URL}${path}`, init); // send the request
  } catch { // if something went wrong
    throw new ApiError(UNREACHABLE); // the server does not answer
  } // end of the error handling
  if (!res.ok) { // did the server answer with an error?
    const detail = await readDetail(res); // the error text of the server
    throw new ApiError(detail ?? `The server returned ${res.status} ${res.statusText}.`, res.status); // show the error text, or the status number
  } // end of this if check
  return (await res.json()) as T; // read the reply as JSON
} // end of call function

/** Whether the backend has a Gemini API key, so Gemini can write the questions. */
export function getGeneratorStatus(): Promise<GeneratorStatus> { // ask if Gemini can be used
  return call<GeneratorStatus>("/questions/generator"); // send the request
} // end of getGeneratorStatus function

/**
 * New questions, one per kind, written by Gemini through the backend (the API key stays there).
 * The role, level and profile text are sent to Google; `asked` avoids repeats.
 */
export async function generateQuestions(body: { // ask for new questions
  job_role: string; // the job role
  experience_level: string; // the level
  kinds: ("technical" | "behavioural")[]; // the kinds that are needed
  profile?: string; // the CV text, if there is one
  asked: string[]; // questions to avoid
  interviewer?: Interviewer; // the interviewer style
}): Promise<GeneratedQuestion[]> { // the reply is a list of questions
  const data = await call<{ questions: GeneratedQuestion[] }>("/questions/generate", { // send the request
    method: "POST", // send data to the server
    headers: { "Content-Type": "application/json" }, // the data is JSON (JavaScript Object Notation)
    body: JSON.stringify({ ...body, asked: body.asked.slice(-200) }), // send at most the last 200 asked questions
  }); // end of data
  return data.questions; // give back the questions
} // end of this part

export interface FollowUpQuestion { // one follow-up question
  text: string; // its text
  topic: string; // its topic
  source: "local" | "gemini"; // who wrote it
  key_points: KeyPoints; // its key points
} // end of FollowUpQuestion

/**
 * A follow-up to an answer whose analysis is ready, or null when there is nothing useful to ask.
 * With `use_gemini` the backend sends the answer's transcript to Google; otherwise it stays local.
 */
export async function getFollowUp( // ask for a follow-up question
  body: { // the data to send
    job_id: string; // the id of the analysis
    job_role: string; // the job role
    experience_level: string; // the level
    kind: "technical" | "behavioural"; // the kind of question
    asked: string[]; // questions to avoid
    use_gemini: boolean; // may Gemini write it?
    interviewer?: Interviewer; // the interviewer style
  }, // end of body
  signal: AbortSignal, // allows us to stop
): Promise<FollowUpQuestion | null> { // end of the inputs of getFollowUp function; the body starts
  const data = await call<{ question: FollowUpQuestion | null }>("/questions/follow-up", { // send the request
    method: "POST", // send data to the server
    headers: { "Content-Type": "application/json" }, // the data is JSON (JavaScript Object Notation)
    body: JSON.stringify(body), // the data as JSON text
    signal, // allows us to stop the request
  }); // end of data
  return data.question; // give back the question, or null
} // end of getFollowUp function

/** Text of a PDF, Word (.docx) or text CV, read on the local backend (the file is not stored). */
export async function extractProfileText(file: File): Promise<{ text: string; truncated: boolean; words: number }> { // get the text out of a CV file
  const form = new FormData(); // a form to send the file
  form.append("file", file, file.name); // add the file
  return call("/profile/extract", { method: "POST", body: form }); // send it to the server
} // end of extractProfileText function
