import type { Question, QuestionResult, SessionRecord } from "./types";
import { analysed, coverage, fillerRate, questionKey } from "./progress";
import { measuredValues, pitchRange } from "./scoring";

// "Practise this next": a few suggestions from the saved results, made with fixed rules. Every reason
// quotes the candidate's own numbers, and nothing is suggested from too few answers. Long pauses are
// left out on purpose: pausing to think is neither good nor bad.

export type Focus = "content" | "structure" | "fillers" | "pace" | "pitch" | "variety";

export interface Recommendation {
  focus: Focus;
  title: string;
  reason: string;
  /** The question to answer again, with the session it came from. Absent: start a new interview. */
  retry?: { record: SessionRecord; question: Question };
  /** Interview type to start when there is no question to repeat. */
  interviewType: "technical" | "behavioural";
}

const MAX_RECOMMENDATIONS = 3;
/** Only the latest answers count, so advice follows how the candidate does now. */
const RECENT_ANSWERS = 15;
const LOW_COVERAGE = 60; // percent of core key points
const MIN_STORIES = 2;
const MIN_DELIVERY_ANSWERS = 2;
const MIN_FILLER_SPEECH_S = 60;
/** Rule of thumb: an occasional filler is normal in speech. */
const HIGH_FILLER_RATE = 5; // per minute
/** The reference range is 120 to 160 words per minute; small differences are not worth advice. */
const SLOW_WPM = 110;
const FAST_WPM = 170;
/** Same as PITCH_NARROW_ST in ie_models: rare for people speaking freely. */
const NARROW_PITCH_ST = 3;
const MIN_ANSWERS_FOR_VARIETY = 3;

interface Answer {
  record: SessionRecord;
  result: QuestionResult;
  attempts: number;
}

const STAR_ADVICE = [
  { part: "situation", title: "Set the scene in your stories" },
  { part: "task", title: "Say what you were responsible for" },
  { part: "action", title: "Describe what you did yourself" },
  { part: "result", title: "Finish your stories with the result" },
];

/** The latest analysed attempt at each question, newest first. An earlier attempt no longer counts. */
function latestAnswers(records: SessionRecord[]): Answer[] {
  const all = records
    .flatMap((record) => record.results.filter(analysed).map((result) => ({ record, result, attempts: 1 })))
    .sort((a, b) => b.result.answered_at.localeCompare(a.result.answered_at));
  const latest = new Map<string, Answer>();
  for (const a of all) {
    const known = latest.get(questionKey(a.result));
    if (known) known.attempts += 1;
    else latest.set(questionKey(a.result), a);
  }
  return [...latest.values()].slice(0, RECENT_ANSWERS);
}

const kindOf = (r: QuestionResult) => r.answer_score?.kind ?? r.question.key_points?.kind;

export function recommend(records: SessionRecord[]): Recommendation[] {
  const answers = latestAnswers(records);
  const results = answers.map((a) => a.result);
  const main = answers.filter((a) => !a.result.question.follow_up_to);
  const out: Recommendation[] = [];
  const used = new Set<Answer>();

  /** Adds a suggestion to repeat the first candidate, preferring a question not already suggested. */
  const add = (focus: Focus, title: string, reason: string, candidates: Answer[]) => {
    const target = candidates.find((a) => !used.has(a)) ?? candidates[0];
    if (!target) return;
    used.add(target);
    out.push({
      focus,
      title,
      reason,
      retry: { record: target.record, question: target.result.question },
      interviewType: kindOf(target.result) === "behavioural" ? "behavioural" : "technical",
    });
  };

  // 1. The question with the lowest coverage; ones already repeated give way to ones that were not.
  const weak = main
    .filter((a) => (coverage(a.result) ?? 100) < LOW_COVERAGE)
    .sort((a, b) => a.attempts - b.attempts || coverage(a.result)! - coverage(b.result)!);
  if (weak.length) {
    const core = weak[0].result.answer_score!.key_points.filter((k) => k.level === "core");
    const covered = core.filter((k) => k.covered).length;
    const when = weak[0].attempts > 1 ? " on your last attempt" : "";
    add("content", "Cover more of the key points", `You covered ${covered} of ${core.length} key points${when}.`, weak);
  }

  // 2. The STAR part missing most often from behavioural stories.
  const stories = main.filter((a) => a.result.answer_score?.star.length === STAR_ADVICE.length);
  if (stories.length >= MIN_STORIES) {
    const missing = STAR_ADVICE.map((_, i) => stories.filter((a) => !a.result.answer_score!.star[i].covered));
    // The result comes last and is the part interviewers wait for, so it wins a tie.
    const worst = missing.reduce((best, m, i) => (m.length >= missing[best].length ? i : best), 0);
    if (missing[worst].length >= Math.max(MIN_STORIES, stories.length / 2)) {
      const { part, title } = STAR_ADVICE[worst];
      add("structure", title,
        missing[worst].length === stories.length
          ? `The ${part} was not found in any of your last ${stories.length} behavioural answers.`
          : `The ${part} was not found in ${missing[worst].length} of your last ${stories.length} behavioural answers.`,
        missing[worst]);
    }
  }

  // 3. Filler words, as a rate over all recent speech.
  const withFillers = answers.filter((a) => fillerRate([a.result]) !== null);
  const speech = withFillers.reduce((t, a) => t + a.result.measured_delivery!.speaking_s, 0);
  const rate = fillerRate(results);
  if (rate !== null && rate >= HIGH_FILLER_RATE && withFillers.length >= MIN_DELIVERY_ANSWERS && speech >= MIN_FILLER_SPEECH_S) {
    const most = withFillers
      .filter((a) => main.includes(a) && fillerRate([a.result])! > 0)
      .sort((a, b) => fillerRate([b.result])! - fillerRate([a.result])!);
    add("fillers", "Swap filler words for a short pause",
      `About ${rate} fillers per minute over your last ${withFillers.length} answers.`, most);
  }

  // 4. Average pace clearly outside the comfortable range.
  const paceOf = (a: Answer) => measuredValues([a.result], "speaking_pace")[0];
  const paced = answers.filter((a) => paceOf(a) !== undefined);
  if (paced.length >= MIN_DELIVERY_ANSWERS) {
    const pace = Math.round(paced.reduce((t, a) => t + paceOf(a), 0) / paced.length);
    const fast = pace > FAST_WPM;
    if (fast || pace < SLOW_WPM) {
      const furthest = paced
        .filter((a) => main.includes(a))
        .sort((a, b) => (fast ? paceOf(b) - paceOf(a) : paceOf(a) - paceOf(b)));
      add("pace", fast ? "Slow down a little" : "Pick up the pace a little",
        `You averaged ${pace} words per minute over your last ${paced.length} answers. 120 to 160 is easy to follow.`,
        furthest);
    }
  }

  // 5. Pitch that hardly moves.
  const pitched = answers.filter((a) => pitchRange(a.result) !== null);
  if (pitched.length >= MIN_DELIVERY_ANSWERS) {
    const range = pitched.reduce((t, a) => t + pitchRange(a.result)!, 0) / pitched.length;
    if (range < NARROW_PITCH_ST) {
      add("pitch", "Let your voice move more",
        `Your pitch moved about ${range.toFixed(1)} semitones over your last ${pitched.length} answers. 3.5 to 7 is typical.`,
        pitched.filter((a) => main.includes(a)).sort((a, b) => pitchRange(a.result)! - pitchRange(b.result)!));
    }
  }

  // 6. A kind of question never practised.
  const kinds = new Set(records.flatMap((r) => r.results).map(kindOf));
  if (main.length >= MIN_ANSWERS_FOR_VARIETY && kinds.has("technical") !== kinds.has("behavioural")) {
    const other = kinds.has("technical") ? "behavioural" : "technical";
    out.push({
      focus: "variety",
      title: `Try a ${other} interview`,
      reason: `All your answers so far were to ${other === "technical" ? "behavioural" : "technical"} questions.`,
      interviewType: other,
    });
  }
  return out.slice(0, MAX_RECOMMENDATIONS);
}

/** Whether there is any analysed answer to base suggestions on. */
export const hasAnalysedAnswers = (records: SessionRecord[]) => records.some((r) => r.results.some(analysed));
