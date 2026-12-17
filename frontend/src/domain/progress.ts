import type { DeliveryMetric, QuestionResult, SessionRecord } from "./types"; // load the types DeliveryMetric, QuestionResult, SessionRecord from our own "types" file
import { measuredValues, pitchRange } from "./scoring"; // load measuredValues, pitchRange from our own "scoring" file

// Comparisons between attempts and across sessions. Only measured or scored values are used; a value
// that is missing stays null and is never filled in.

const norm = (text: string) => text.toLowerCase().replace(/\s+/g, " ").trim(); // make texts comparable: small letters, single spaces
const mean = (xs: number[]) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null); // the average of numbers, or null for an empty list

function metricValue(r: QuestionResult, signal: DeliveryMetric["signal"]): number | null { // get one measured number of an answer
  return measuredValues([r], signal)[0] ?? null; // the first value, or null if it was not measured
} // end of metricValue function

/** Share of core key points covered (0..100), or null when the answer was not scored. */
export function coverage(r: QuestionResult): number | null { // how many main key points were covered, in percent
  const c = r.answer_score?.completeness; // the completeness from the answer score (0 to 1)
  return typeof c === "number" ? Math.round(c * 100) : null; // change it to percent, or null if missing
} // end of coverage function

/** Fillers per minute of speech over several answers, so long and short answers compare fairly. */
export function fillerRate(results: QuestionResult[]): number | null { // filler words ("um", "uh") per minute
  let fillers = 0; // total number of fillers
  let seconds = 0; // total seconds of speech
  for (const r of results) { // go through the answers
    const n = metricValue(r, "filler_words"); // fillers in this answer
    const s = r.measured_delivery?.speaking_s ?? 0; // seconds spoken in this answer
    if (n === null || s <= 0) continue; // skip it if something was not measured
    fillers += n; // add the fillers
    seconds += s; // add the seconds
  } // end of this loop
  return seconds > 0 ? Math.round((fillers / (seconds / 60)) * 10) / 10 : null; // fillers per minute with one decimal
} // end of fillerRate function

export interface Attempt { // the numbers of one try
  coverage: number | null; // key points covered, in percent
  pace: number | null; // words per minute
  longPauses: number | null; // number of long pauses
  fillerRate: number | null; // fillers per minute
  pitchRange: number | null; // how much the voice goes up and down
} // end of Attempt

export interface AttemptPair { // two tries to compare
  previous: Attempt; // the earlier try
  current: Attempt; // this try
  /** 2 for the second attempt, and so on. */
  number: number; // which try this is
} // end of AttemptPair

const toAttempt = (r: QuestionResult): Attempt => ({ // collect the numbers of one answer
  coverage: coverage(r), // key points covered
  pace: metricValue(r, "speaking_pace"), // speaking speed
  longPauses: metricValue(r, "long_pauses"), // long pauses
  fillerRate: fillerRate([r]), // fillers per minute
  pitchRange: pitchRange(r), // voice movement
}); // end of toAttempt

export const analysed = (r: QuestionResult) => !!(r.answer_score || r.measured_delivery) && r.analysis_status !== "error"; // true when an answer has results and no error

/**
 * Identifies a question across sessions. Follow-ups share wordings ("What else matters here?"), so the
 * question they follow is part of it.
 */
export const questionKey = (r: QuestionResult) => norm(`${r.question.follow_up_to ?? ""}|${r.question.text}`); // build a text that identifies the question

/** This answer and the latest earlier analysed answer to the same question, or null when there is none. */
export function compareWithPrevious(records: SessionRecord[], current: QuestionResult): AttemptPair | null { // find the earlier try of the same question
  if (!analysed(current)) return null; // stop if this answer has no results
  const earlier = records // all earlier answers
    .flatMap((r) => r.results) // put the answers of all sessions in one list
    .filter((r) => questionKey(r) === questionKey(current) && r.answered_at < current.answered_at && analysed(r)) // same question, answered earlier, with results
    .sort((a, b) => b.answered_at.localeCompare(a.answered_at)); // newest first
  if (!earlier.length) return null; // nothing to compare with
  return { previous: toAttempt(earlier[0]), current: toAttempt(current), number: earlier.length + 1 }; // give both tries and the try number
} // end of compareWithPrevious function

export interface ProgressPoint { // one point in the progress chart
  sessionId: string; // which session it is
  date: string; // when it was
  role: string; // the job role
  coverage: number | null; // average key points covered
  pace: number | null; // average speaking speed
  fillerRate: number | null; // fillers per minute
  pitchRange: number | null; // average voice movement
} // end of ProgressPoint

/**
 * One point per session, oldest first. Repeats of a single question are left out: they are compared
 * with the earlier attempt in their own report, and would look like progress across interviews here.
 * Coverage leaves out follow-ups, which ask only for what the first answer missed.
 */
export function progressPoints(records: SessionRecord[]): ProgressPoint[] { // make the points for the progress chart
  return records // start with all sessions
    .filter((r) => !r.session.is_retry) // leave out repeated single questions
    .map((r) => { // turn each session into one point
      const results = r.results.filter(analysed); // only answers with results
      const c = mean(results.filter((r) => !r.question.follow_up_to).map(coverage).filter((v): v is number => v !== null)); // average coverage without follow-up questions
      const p = mean(measuredValues(results, "speaking_pace")); // average speaking speed
      const pitch = mean(results.map(pitchRange).filter((v): v is number => v !== null)); // average voice movement
      return { // give back these values
        sessionId: r.session.id, // the session id
        date: r.started_at, // the date
        role: r.session.job_role, // the job role
        coverage: c === null ? null : Math.round(c), // rounded coverage, or null
        pace: p === null ? null : Math.round(p), // rounded speed, or null
        fillerRate: fillerRate(results), // fillers per minute
        pitchRange: pitch === null ? null : Math.round(pitch * 10) / 10, // voice movement with one decimal, or null
      }; // end of the returned result
    }) // end of this list
    .filter((p) => p.coverage !== null || p.pace !== null || p.fillerRate !== null || p.pitchRange !== null) // drop sessions without any number
    .sort((a, b) => a.date.localeCompare(b.date)); // oldest first
} // end of progressPoints function
