import type { PracticeQuestion, QuestionMatch } from "./local/questionBank"; // load the types PracticeQuestion, QuestionMatch from our own "questionBank" file
import { ApiError } from "./apiClient"; // load ApiError from our own "apiClient" file
import { API_BASE_URL } from "./config"; // load API_BASE_URL from our own "config" file
import { readDetail } from "./textEmotionApi"; // load readDetail from our own "textEmotionApi" file

interface MatchResponse { // the form of the reply
  matches: { id: string; similarity: number; evidence: string }[]; // for each question: id, score and the fitting line
} // end of MatchResponse

/**
 * Ranks practice questions by how well they fit the candidate's CV or job description, using the
 * backend's sentence encoder. The text goes only to the local backend, which does not store it.
 * Returns each question's match, keyed by the question text.
 */
export async function matchQuestions(profile: string, questions: PracticeQuestion[]): Promise<Map<string, QuestionMatch>> { // compare questions with the CV
  let res: Response; // will hold the server's reply
  try { // try the steps below and catch any error
    res = await fetch(`${API_BASE_URL}/analysis/question-match`, { // send the request
      method: "POST", // send data to the server
      headers: { "Content-Type": "application/json" }, // the data is JSON (JavaScript Object Notation)
      body: JSON.stringify({ // the data as JSON text
        profile, // the CV text
        questions: questions.map((q, i) => ({ id: String(i), text: q.text, topic: q.topic })), // each question with a number as id
      }), // end of body
    }); // end of res
  } catch { // if something went wrong
    throw new ApiError("Could not reach the backend to match questions to your text."); // the server does not answer
  } // end of the error handling
  if (!res.ok) { // did the server answer with an error?
    const detail = await readDetail(res); // the error text of the server
    throw new ApiError(detail ?? `The server returned ${res.status} ${res.statusText}.`, res.status); // show the error text, or the status number
  } // end of this if check
  const data = (await res.json()) as MatchResponse; // read the reply
  return new Map(data.matches.map((m) => [questions[Number(m.id)].text, { similarity: m.similarity, evidence: m.evidence }])); // a list of matches, found by question text
} // end of matchQuestions function
