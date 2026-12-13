import type { Interviewer, KeyPoints } from "../domain/types";
import { ApiError } from "./apiClient";
import { API_BASE_URL } from "./config";
import { readDetail } from "./textEmotionApi";

const UNREACHABLE = "Could not reach the backend. Check that it is running on port 8000.";

export interface GeneratorStatus {
  available: boolean;
  model: string;
  notice: string;
}

export interface GeneratedQuestion {
  text: string;
  topic: string;
  kind: "technical" | "behavioural";
  reason: string;
  key_points: KeyPoints;
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, init);
  } catch {
    throw new ApiError(UNREACHABLE);
  }
  if (!res.ok) {
    const detail = await readDetail(res);
    throw new ApiError(detail ?? `The server returned ${res.status} ${res.statusText}.`, res.status);
  }
  return (await res.json()) as T;
}

/** Whether the backend has a Gemini API key, so Gemini can write the questions. */
export function getGeneratorStatus(): Promise<GeneratorStatus> {
  return call<GeneratorStatus>("/questions/generator");
}

/**
 * New questions, one per kind, written by Gemini through the backend (the API key stays there).
 * The role, level and profile text are sent to Google; `asked` avoids repeats.
 */
export async function generateQuestions(body: {
  job_role: string;
  experience_level: string;
  kinds: ("technical" | "behavioural")[];
  profile?: string;
  asked: string[];
  interviewer?: Interviewer;
}): Promise<GeneratedQuestion[]> {
  const data = await call<{ questions: GeneratedQuestion[] }>("/questions/generate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...body, asked: body.asked.slice(-200) }),
  });
  return data.questions;
}

export interface FollowUpQuestion {
  text: string;
  topic: string;
  source: "local" | "gemini";
  key_points: KeyPoints;
}

/**
 * A follow-up to an answer whose analysis is ready, or null when there is nothing useful to ask.
 * With `use_gemini` the backend sends the answer's transcript to Google; otherwise it stays local.
 */
export async function getFollowUp(
  body: {
    job_id: string;
    job_role: string;
    experience_level: string;
    kind: "technical" | "behavioural";
    asked: string[];
    use_gemini: boolean;
    interviewer?: Interviewer;
  },
  signal: AbortSignal,
): Promise<FollowUpQuestion | null> {
  const data = await call<{ question: FollowUpQuestion | null }>("/questions/follow-up", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  return data.question;
}

/** Text of a PDF, Word (.docx) or text CV, read on the local backend (the file is not stored). */
export async function extractProfileText(file: File): Promise<{ text: string; truncated: boolean; words: number }> {
  const form = new FormData();
  form.append("file", file, file.name);
  return call("/profile/extract", { method: "POST", body: form });
}
