import type { Question, QuestionResult, SessionRecord } from "./types"; // load the types Question, QuestionResult, SessionRecord from our own "types" file
import { analysed, coverage, fillerRate, questionKey } from "./progress"; // load analysed, coverage, fillerRate, questionKey from our own "progress" file
import { measuredValues, pitchRange } from "./scoring"; // load measuredValues, pitchRange from our own "scoring" file

// "Practise this next": a few suggestions from the saved results, made with fixed rules. Every reason
// quotes the candidate's own numbers, and nothing is suggested from too few answers. Long pauses are
// left out on purpose: pausing to think is neither good nor bad.

export type Focus = "content" | "structure" | "fillers" | "pace" | "pitch" | "variety"; // the things an advice can be about

export interface Recommendation { // one advice for the user
  focus: Focus; // what it is about
  title: string; // its heading
  reason: string; // why it is given
  /** The question to answer again, with the session it came from. Absent: start a new interview. */
  retry?: { record: SessionRecord; question: Question }; // the question to repeat, if there is one
  /** Interview type to start when there is no question to repeat. */
  interviewType: "technical" | "behavioural"; // the kind of interview to start
} // end of Recommendation

const MAX_RECOMMENDATIONS = 3; // show at most three advices
/** Only the latest answers count, so advice follows how the candidate does now. */
const RECENT_ANSWERS = 15; // look only at the last 15 answers
const LOW_COVERAGE = 60; // percent of core key points
const MIN_STORIES = 2; // at least two story answers are needed
const MIN_DELIVERY_ANSWERS = 2; // at least two measured answers are needed
const MIN_FILLER_SPEECH_S = 60; // at least 60 seconds of speech are needed
/** Rule of thumb: an occasional filler is normal in speech. */
const HIGH_FILLER_RATE = 5; // per minute
/** The reference range is 120 to 160 words per minute; small differences are not worth advice. */
const SLOW_WPM = 110; // slower than this is slow (words per minute)
const FAST_WPM = 170; // faster than this is fast (words per minute)
/** Same as PITCH_NARROW_ST in ie_models: rare for people speaking freely. */
const NARROW_PITCH_ST = 3; // less than 3 semitones is a flat voice
const MIN_ANSWERS_FOR_VARIETY = 3; // at least three answers before advising another kind

interface Answer { // one answer with its session
  record: SessionRecord; // the session
  result: QuestionResult; // the result of the answer
  attempts: number; // how often this question was tried
} // end of Answer

const STAR_ADVICE = [ // advice for each STAR part (Situation, Task, Action, Result)
  { part: "situation", title: "Set the scene in your stories" }, // advice when the situation is missing
  { part: "task", title: "Say what you were responsible for" }, // advice when the task is missing
  { part: "action", title: "Describe what you did yourself" }, // advice when the action is missing
  { part: "result", title: "Finish your stories with the result" }, // advice when the result is missing
]; // end of STAR_ADVICE

/** The latest analysed attempt at each question, newest first. An earlier attempt no longer counts. */
function latestAnswers(records: SessionRecord[]): Answer[] { // get the newest answer to each question
  const all = records // collect all answers
    .flatMap((record) => record.results.filter(analysed).map((result) => ({ record, result, attempts: 1 }))) // each answer with results, together with its session
    .sort((a, b) => b.result.answered_at.localeCompare(a.result.answered_at)); // newest first
  const latest = new Map<string, Answer>(); // the newest answer of each question
  for (const a of all) { // go through all answers
    const known = latest.get(questionKey(a.result)); // was this question seen already?
    if (known) known.attempts += 1; // then count one more try
    else latest.set(questionKey(a.result), a); // otherwise remember this answer
  } // end of this loop
  return [...latest.values()].slice(0, RECENT_ANSWERS); // give back the newest 15
} // end of latestAnswers function

const kindOf = (r: QuestionResult) => r.answer_score?.kind ?? r.question.key_points?.kind; // is the question technical or behavioural?

export function recommend(records: SessionRecord[]): Recommendation[] { // make the advice list
  const answers = latestAnswers(records); // the newest answers
  const results = answers.map((a) => a.result); // only their results
  const main = answers.filter((a) => !a.result.question.follow_up_to); // only main questions, no follow-ups
  const out: Recommendation[] = []; // the advice list, empty at first
  const used = new Set<Answer>(); // answers already used in an advice

  /** Adds a suggestion to repeat the first candidate, preferring a question not already suggested. */
  const add = (focus: Focus, title: string, reason: string, candidates: Answer[]) => { // helper that adds one advice
    const target = candidates.find((a) => !used.has(a)) ?? candidates[0]; // prefer an answer not used yet
    if (!target) return; // stop if there is none
    used.add(target); // mark it as used
    out.push({ // add the advice
      focus, // what it is about
      title, // its heading
      reason, // its reason
      retry: { record: target.record, question: target.result.question }, // the question to repeat
      interviewType: kindOf(target.result) === "behavioural" ? "behavioural" : "technical", // the kind of this question
    }); // end of the out.push call
  }; // end of add

  // 1. The question with the lowest coverage; ones already repeated give way to ones that were not.
  const weak = main // answers with too few key points
    .filter((a) => (coverage(a.result) ?? 100) < LOW_COVERAGE) // coverage under 60 percent
    .sort((a, b) => a.attempts - b.attempts || coverage(a.result)! - coverage(b.result)!); // least tried first, then lowest coverage
  if (weak.length) { // is there any?
    const core = weak[0].result.answer_score!.key_points.filter((k) => k.level === "core"); // the main key points of the weakest answer
    const covered = core.filter((k) => k.covered).length; // how many were covered
    const when = weak[0].attempts > 1 ? " on your last attempt" : ""; // say "last attempt" if it was repeated
    add("content", "Cover more of the key points", `You covered ${covered} of ${core.length} key points${when}.`, weak); // add this advice
  } // end of this if check

  // 2. The STAR part missing most often from behavioural stories.
  const stories = main.filter((a) => a.result.answer_score?.star.length === STAR_ADVICE.length); // story answers checked for all four STAR parts
  if (stories.length >= MIN_STORIES) { // are there enough?
    const missing = STAR_ADVICE.map((_, i) => stories.filter((a) => !a.result.answer_score!.star[i].covered)); // for each part, the answers where it is missing
    // The result comes last and is the part interviewers wait for, so it wins a tie.
    const worst = missing.reduce((best, m, i) => (m.length >= missing[best].length ? i : best), 0); // the part that is missing most often
    if (missing[worst].length >= Math.max(MIN_STORIES, stories.length / 2)) { // is it missing in at least half of them?
      const { part, title } = STAR_ADVICE[worst]; // the name and heading of that part
      add("structure", title, // add this advice
        missing[worst].length === stories.length // is it missing in all of them?
          ? `The ${part} was not found in any of your last ${stories.length} behavioural answers.` // text for "in any answer"
          : `The ${part} was not found in ${missing[worst].length} of your last ${stories.length} behavioural answers.`, // text for "in some answers"
        missing[worst]); // the answers where it is missing
    } // end of this if check
  } // end of this if check

  // 3. Filler words, as a rate over all recent speech.
  const withFillers = answers.filter((a) => fillerRate([a.result]) !== null); // answers where fillers were measured
  const speech = withFillers.reduce((t, a) => t + a.result.measured_delivery!.speaking_s, 0); // total seconds of speech
  const rate = fillerRate(results); // fillers per minute over all answers
  if (rate !== null && rate >= HIGH_FILLER_RATE && withFillers.length >= MIN_DELIVERY_ANSWERS && speech >= MIN_FILLER_SPEECH_S) { // is the rate high, and is there enough speech?
    const most = withFillers // find the answers with most fillers
      .filter((a) => main.includes(a) && fillerRate([a.result])! > 0) // main questions with at least one filler
      .sort((a, b) => fillerRate([b.result])! - fillerRate([a.result])!); // highest rate first
    add("fillers", "Swap filler words for a short pause", // add this advice
      `About ${rate} fillers per minute over your last ${withFillers.length} answers.`, most); // with the user's own number
  } // end of this if check

  // 4. Average pace clearly outside the comfortable range.
  const paceOf = (a: Answer) => measuredValues([a.result], "speaking_pace")[0]; // the speaking speed of an answer
  const paced = answers.filter((a) => paceOf(a) !== undefined); // answers where the speed was measured
  if (paced.length >= MIN_DELIVERY_ANSWERS) { // are there enough?
    const pace = Math.round(paced.reduce((t, a) => t + paceOf(a), 0) / paced.length); // the average speed
    const fast = pace > FAST_WPM; // is it too fast?
    if (fast || pace < SLOW_WPM) { // is it too fast or too slow?
      const furthest = paced // find the answers furthest from normal
        .filter((a) => main.includes(a)) // only main questions
        .sort((a, b) => (fast ? paceOf(b) - paceOf(a) : paceOf(a) - paceOf(b))); // fastest or slowest first
      add("pace", fast ? "Slow down a little" : "Pick up the pace a little", // add this advice
        `You averaged ${pace} words per minute over your last ${paced.length} answers. 120 to 160 is easy to follow.`, // with the user's own number
        furthest); // the answers to repeat
    } // end of this if check
  } // end of this if check

  // 5. Pitch that hardly moves.
  const pitched = answers.filter((a) => pitchRange(a.result) !== null); // answers where the voice movement was measured
  if (pitched.length >= MIN_DELIVERY_ANSWERS) { // are there enough?
    const range = pitched.reduce((t, a) => t + pitchRange(a.result)!, 0) / pitched.length; // the average voice movement
    if (range < NARROW_PITCH_ST) { // is the voice too flat?
      add("pitch", "Let your voice move more", // add this advice
        `Your pitch moved about ${range.toFixed(1)} semitones over your last ${pitched.length} answers. 3.5 to 7 is typical.`, // with the user's own number
        pitched.filter((a) => main.includes(a)).sort((a, b) => pitchRange(a.result)! - pitchRange(b.result)!)); // flattest main answers first
    } // end of this if check
  } // end of this if check

  // 6. A kind of question never practised.
  const kinds = new Set(records.flatMap((r) => r.results).map(kindOf)); // the kinds of questions practised so far
  if (main.length >= MIN_ANSWERS_FOR_VARIETY && kinds.has("technical") !== kinds.has("behavioural")) { // enough answers, but only one kind?
    const other = kinds.has("technical") ? "behavioural" : "technical"; // the kind that was never practised
    out.push({ // add this advice
      focus: "variety", // it is about trying something new
      title: `Try a ${other} interview`, // its heading
      reason: `All your answers so far were to ${other === "technical" ? "behavioural" : "technical"} questions.`, // its reason
      interviewType: other, // start this kind of interview
    }); // end of the out.push call
  } // end of this if check
  return out.slice(0, MAX_RECOMMENDATIONS); // give back at most three
} // end of recommend function

/** Whether there is any analysed answer to base suggestions on. */
export const hasAnalysedAnswers = (records: SessionRecord[]) => records.some((r) => r.results.some(analysed)); // is there any answer with results?
