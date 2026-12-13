import type { Question, Session, SessionCreate } from "../domain/types";
import { USE_LOCAL_QUESTIONS } from "./config";
import { httpInterviewApi } from "./apiClient";
import { localInterviewApi } from "./local/localInterviewApi";

/**
 * The one door from viewmodels to the interview flow (sessions, questions, answer progress).
 * It returns no feedback: results come from the live analysis services (transcription,
 * delivery, text emotion, gaze), which are called directly.
 */
export interface InterviewApi {
  readonly mode: "local" | "http";
  createSession(body: SessionCreate): Promise<Session>;
  nextQuestion(sessionId: string): Promise<Question | null>;
  /** A new one-question session that repeats a question, to compare with the earlier attempt. */
  createRetry?(from: Session, question: Question): Promise<Session>;
  /**
   * Waits for the analysis of an answer and, when there is something worth asking, makes a follow-up
   * the next question. Resolves to false (never rejects) when there is none, or when aborted.
   */
  prepareFollowUp?(sessionId: string, question: Question, jobId: string, signal: AbortSignal): Promise<boolean>;
  /** Marks the question answered. `recording` is the webm from MediaRecorder. */
  submitAnswer(sessionId: string, questionId: string, recording: Blob): Promise<void>;
  /** The candidate ended the interview: stop preparing questions and forget the CV text. */
  endSession?(sessionId: string): Promise<void>;
}

export const interviewApi: InterviewApi = USE_LOCAL_QUESTIONS ? localInterviewApi : httpInterviewApi;
