import type { AnswerScoreResult } from "../domain/types";
import { ApiError } from "./apiClient";
import { API_BASE_URL } from "./config";
import { readDetail } from "./textEmotionApi";

const UNREACHABLE = "Could not reach the backend for answer scoring. Check that it is running on port 8000.";

/** Scores the reviewed transcript against the question's reference key points (local models). */
export async function scoreAnswer(question: string, transcript: string, signal?: AbortSignal): Promise<AnswerScoreResult> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}/analysis/answer-score`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, transcript }),
      signal,
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError(UNREACHABLE);
  }
  if (!res.ok) {
    const detail = await readDetail(res);
    if (res.status === 422) throw new ApiError(detail ?? "The answer could not be scored.", 422);
    if (res.status === 503) throw new ApiError(detail ?? "The answer-scoring models are not available.", 503);
    if (res.status >= 500 && !detail) throw new ApiError(UNREACHABLE, res.status);
    throw new ApiError(detail ?? `The server returned ${res.status} ${res.statusText}.`, res.status);
  }
  return (await res.json()) as AnswerScoreResult;
}
