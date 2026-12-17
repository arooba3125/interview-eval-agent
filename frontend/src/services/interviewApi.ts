import type { Question, Session, SessionCreate } from "../domain/types"; // load the types Question, Session, SessionCreate from our own "types" file
import { USE_LOCAL_QUESTIONS } from "./config"; // load USE_LOCAL_QUESTIONS from our own "config" file
import { httpInterviewApi } from "./apiClient"; // load httpInterviewApi from our own "apiClient" file
import { localInterviewApi } from "./local/localInterviewApi"; // load localInterviewApi from our own "localInterviewApi" file

/**
 * The one door from viewmodels to the interview flow (sessions, questions, answer progress).
 * It returns no feedback: results come from the live analysis services (transcription,
 * delivery, text emotion, gaze), which are called directly.
 */
export interface InterviewApi { // the steps every version must offer
  readonly mode: "local" | "http"; // which version it is
  createSession(body: SessionCreate): Promise<Session>; // start a session
  nextQuestion(sessionId: string): Promise<Question | null>; // get the next question, or null
  /** A new one-question session that repeats a question, to compare with the earlier attempt. */
  createRetry?(from: Session, question: Question): Promise<Session>; // start a session that repeats one question
  /**
   * Waits for the analysis of an answer and, when there is something worth asking, makes a follow-up
   * the next question. Resolves to false (never rejects) when there is none, or when aborted.
   */
  prepareFollowUp?(sessionId: string, question: Question, jobId: string, signal: AbortSignal): Promise<boolean>; // try to add a follow-up question
  /** Marks the question answered. `recording` is the webm from MediaRecorder. */
  submitAnswer(sessionId: string, questionId: string, recording: Blob): Promise<void>; // save that a question was answered
  /** The candidate ended the interview: stop preparing questions and forget the CV text. */
  endSession?(sessionId: string): Promise<void>; // end the session
} // end of InterviewApi

export const interviewApi: InterviewApi = USE_LOCAL_QUESTIONS ? localInterviewApi : httpInterviewApi; // use the browser version or the server version
