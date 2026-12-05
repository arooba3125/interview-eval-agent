import type { PracticeQuestion, QuestionMatch } from "./local/questionBank";
import { ApiError } from "./apiClient";
import { API_BASE_URL } from "./config";
import { readDetail } from "./textEmotionApi";

interface MatchResponse {
  matches: { id: string; similarity: number; evidence: string }[];
}

/**
 * Ranks practice questions by how well they fit the candidate's CV or job description, using the
 * backend's sentence encoder. The text goes only to the local backend, which does not store it.
 * Returns each question's match, keyed by the question text.
 */
export async function matchQuestions(profile: string, questions: PracticeQuestion[]): Promise<Map<string, QuestionMatch>> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}/analysis/question-match`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        profile,
        questions: questions.map((q, i) => ({ id: String(i), text: q.text, topic: q.topic })),
      }),
    });
  } catch {
    throw new ApiError("Could not reach the backend to match questions to your text.");
  }
  if (!res.ok) {
    const detail = await readDetail(res);
    throw new ApiError(detail ?? `The server returned ${res.status} ${res.statusText}.`, res.status);
  }
  const data = (await res.json()) as MatchResponse;
  return new Map(data.matches.map((m) => [questions[Number(m.id)].text, { similarity: m.similarity, evidence: m.evidence }]));
}
