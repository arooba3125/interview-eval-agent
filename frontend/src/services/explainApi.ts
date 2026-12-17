import type { KeyPointScore, PointExplanation } from "../domain/types";
import { ApiError } from "./apiClient";
import { API_BASE_URL } from "./config";
import { readDetail } from "./textEmotionApi";

/** Asks the local scoring model which quoted words led to its decision about a key point. */
export async function explainPoint(p: KeyPointScore, signal?: AbortSignal): Promise<PointExplanation> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}/analysis/explain-point`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ passage: p.evidence, point: p.text, conflict: p.conflict }),
      signal,
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError("Could not reach the backend. Check that it is running on port 8000.");
  }
  if (!res.ok) throw new ApiError((await readDetail(res)) ?? "The explanation could not be made.", res.status);
  return (await res.json()) as PointExplanation;
}
