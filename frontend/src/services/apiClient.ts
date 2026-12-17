import type { Question, Session, SessionCreate } from "../domain/types"; // load the types Question, Session, SessionCreate from our own "types" file
import type { InterviewApi } from "./interviewApi"; // load the type InterviewApi from our own "interviewApi" file
import { API_BASE_URL } from "./config"; // load API_BASE_URL from our own "config" file

export class ApiError extends Error { // our own error type for server problems
  constructor( // runs when the error is made
    message: string, // the error text
    readonly status?: number, // the HTTP (HyperText Transfer Protocol) status number
  ) { // end of the inputs
    super(message); // give the text to the normal error
    this.name = "ApiError"; // the name of this error type
  } // end of this part
} // end of ApiError

async function request<T>(path: string, init?: RequestInit): Promise<T> { // helper for all requests; T is the type of the reply
  let res: Response; // will hold the server's reply
  try { // try the steps below and catch any error
    res = await fetch(`${API_BASE_URL}${path}`, init); // send the request
  } catch { // if something went wrong
    throw new ApiError("Could not reach the interview server. Check that the backend is running."); // the server does not answer
  } // end of the error handling
  if (!res.ok) throw new ApiError(`The server returned ${res.status} ${res.statusText}.`, res.status); // the server answered with an error
  return res.json() as Promise<T>; // read the reply as JSON
} // end of request function

/** Session and question flow from the FastAPI backend. Selected when VITE_USE_MOCK_API=false. */
export const httpInterviewApi: InterviewApi = { // the interview steps done through the server
  mode: "http", // marks this version as "http"

  // The backend question flow does not use a CV, Gemini, follow-ups or interviewer styles, so those choices are not sent.
  createSession: ({ profile_text: _profile, use_gemini: _gemini, follow_ups: _f, gemini_follow_ups: _g, interviewer: _i, ...body }: SessionCreate) => // start a session; leave out choices the server does not know
    request<Session>("/sessions", { // send the request
      method: "POST", // send data to the server
      headers: { "Content-Type": "application/json" }, // the data is JSON (JavaScript Object Notation)
      body: JSON.stringify(body), // the session data as JSON text
    }), // end of this part

  nextQuestion: (sessionId: string) => request<Question | null>(`/sessions/${sessionId}/next-question`), // ask for the next question

  submitAnswer: (sessionId: string, questionId: string, recording: Blob) => { // send a recorded answer
    const form = new FormData(); // a form to send the file
    form.append("question_id", questionId); // add the question id
    // One webm file carries the audio track (and the video track when the camera is on).
    form.append("audio", recording, "answer.webm"); // add the recording
    // The response (placeholder feedback until the backend scores answers) is not shown anywhere.
    return request<unknown>(`/sessions/${sessionId}/answers`, { method: "POST", body: form }).then(() => undefined); // send it and ignore the reply
  }, // end of submitAnswer
}; // end of httpInterviewApi

/** Kept for existing imports. Prefer `interviewApi` from ./interviewApi. */
export const api = httpInterviewApi; // the old name of the same thing
