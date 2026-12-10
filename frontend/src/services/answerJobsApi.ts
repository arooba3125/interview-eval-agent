import type { AnswerJob, KeyPoints } from "../domain/types";
import { ApiError } from "./apiClient";
import { API_BASE_URL } from "./config";
import { readDetail } from "./textEmotionApi";

const UNREACHABLE = "Could not reach the backend. Check that it is running on port 8000.";

function fileNameFor(blob: Blob): string {
  if (blob.type.includes("mp4")) return "answer.mp4";
  if (blob.type.includes("ogg")) return "answer.ogg";
  return "answer.webm";
}

async function fail(res: Response): Promise<never> {
  const detail = await readDetail(res);
  if (res.status >= 500 && !detail) throw new ApiError(UNREACHABLE, res.status);
  throw new ApiError(detail ?? `The server returned ${res.status} ${res.statusText}.`, res.status);
}

/**
 * Queues a recorded answer on the backend and returns at once. The backend transcribes it,
 * measures delivery, scores it and runs text emotion in the background, in submission order.
 */
export async function submitAnswerForAnalysis(recording: Blob, question: string, keyPoints?: KeyPoints): Promise<AnswerJob> {
  const form = new FormData();
  form.append("audio", recording, fileNameFor(recording));
  form.append("question", question);
  // Generated questions bring their own key points; built-in ones are looked up on the server.
  if (keyPoints) form.append("key_points", JSON.stringify(keyPoints));
  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}/analysis/answers`, { method: "POST", body: form });
  } catch {
    throw new ApiError(UNREACHABLE);
  }
  if (!res.ok) return fail(res);
  return (await res.json()) as AnswerJob;
}

/** Progress and results of one queued answer. A 404 means the server no longer has it (restarted). */
export async function getAnswerJob(jobId: string, signal?: AbortSignal): Promise<AnswerJob> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}/analysis/answers/${encodeURIComponent(jobId)}`, { signal });
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError(UNREACHABLE);
  }
  if (!res.ok) return fail(res);
  return (await res.json()) as AnswerJob;
}
