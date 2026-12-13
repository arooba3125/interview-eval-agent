import type { DeliveryMetric, QuestionResult, SessionRecord } from "./types";
import { measuredValues, pitchRange } from "./scoring";

// Comparisons between attempts and across sessions. Only measured or scored values are used; a value
// that is missing stays null and is never filled in.

const norm = (text: string) => text.toLowerCase().replace(/\s+/g, " ").trim();
const mean = (xs: number[]) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null);

function metricValue(r: QuestionResult, signal: DeliveryMetric["signal"]): number | null {
  return measuredValues([r], signal)[0] ?? null;
}

/** Share of core key points covered (0..100), or null when the answer was not scored. */
export function coverage(r: QuestionResult): number | null {
  const c = r.answer_score?.completeness;
  return typeof c === "number" ? Math.round(c * 100) : null;
}

/** Fillers per minute of speech over several answers, so long and short answers compare fairly. */
export function fillerRate(results: QuestionResult[]): number | null {
  let fillers = 0;
  let seconds = 0;
  for (const r of results) {
    const n = metricValue(r, "filler_words");
    const s = r.measured_delivery?.speaking_s ?? 0;
    if (n === null || s <= 0) continue;
    fillers += n;
    seconds += s;
  }
  return seconds > 0 ? Math.round((fillers / (seconds / 60)) * 10) / 10 : null;
}

export interface Attempt {
  coverage: number | null;
  pace: number | null;
  longPauses: number | null;
  fillerRate: number | null;
  pitchRange: number | null;
}

export interface AttemptPair {
  previous: Attempt;
  current: Attempt;
  /** 2 for the second attempt, and so on. */
  number: number;
}

const toAttempt = (r: QuestionResult): Attempt => ({
  coverage: coverage(r),
  pace: metricValue(r, "speaking_pace"),
  longPauses: metricValue(r, "long_pauses"),
  fillerRate: fillerRate([r]),
  pitchRange: pitchRange(r),
});

export const analysed = (r: QuestionResult) => !!(r.answer_score || r.measured_delivery) && r.analysis_status !== "error";

/**
 * Identifies a question across sessions. Follow-ups share wordings ("What else matters here?"), so the
 * question they follow is part of it.
 */
export const questionKey = (r: QuestionResult) => norm(`${r.question.follow_up_to ?? ""}|${r.question.text}`);

/** This answer and the latest earlier analysed answer to the same question, or null when there is none. */
export function compareWithPrevious(records: SessionRecord[], current: QuestionResult): AttemptPair | null {
  if (!analysed(current)) return null;
  const earlier = records
    .flatMap((r) => r.results)
    .filter((r) => questionKey(r) === questionKey(current) && r.answered_at < current.answered_at && analysed(r))
    .sort((a, b) => b.answered_at.localeCompare(a.answered_at));
  if (!earlier.length) return null;
  return { previous: toAttempt(earlier[0]), current: toAttempt(current), number: earlier.length + 1 };
}

export interface ProgressPoint {
  sessionId: string;
  date: string;
  role: string;
  coverage: number | null;
  pace: number | null;
  fillerRate: number | null;
  pitchRange: number | null;
}

/**
 * One point per session, oldest first. Repeats of a single question are left out: they are compared
 * with the earlier attempt in their own report, and would look like progress across interviews here.
 * Coverage leaves out follow-ups, which ask only for what the first answer missed.
 */
export function progressPoints(records: SessionRecord[]): ProgressPoint[] {
  return records
    .filter((r) => !r.session.is_retry)
    .map((r) => {
      const results = r.results.filter(analysed);
      const c = mean(results.filter((r) => !r.question.follow_up_to).map(coverage).filter((v): v is number => v !== null));
      const p = mean(measuredValues(results, "speaking_pace"));
      const pitch = mean(results.map(pitchRange).filter((v): v is number => v !== null));
      return {
        sessionId: r.session.id,
        date: r.started_at,
        role: r.session.job_role,
        coverage: c === null ? null : Math.round(c),
        pace: p === null ? null : Math.round(p),
        fillerRate: fillerRate(results),
        pitchRange: pitch === null ? null : Math.round(pitch * 10) / 10,
      };
    })
    .filter((p) => p.coverage !== null || p.pace !== null || p.fillerRate !== null || p.pitchRange !== null)
    .sort((a, b) => a.date.localeCompare(b.date));
}
