// Local implementation of InterviewApi: sessions and questions run in the browser. It produces no
// feedback or scores: every result shown in the app comes from the live models in the backend.
//
// Sessions continue until the candidate ends them. Questions come from one of:
// - Gemini (through the backend), written for the role and CV a few at a time, with key points;
// - the built-in bank, ordered by how well each question matches the CV (or randomly, not asked
//   before first). The bank is also the fallback when Gemini is unavailable.
// After an answer, a follow-up question can be put in front of the next one (prepareFollowUp).

import type { InterviewApi } from "../interviewApi"; // load the type InterviewApi from our own "interviewApi" file
import type { Question, Session } from "../../domain/types"; // load the types Question, Session from our own "types" file
import { historyStore } from "../historyStore"; // load historyStore from our own "historyStore" file
import { matchQuestions } from "../questionMatchApi"; // load matchQuestions from our own "questionMatchApi" file
import { getAnswerJob } from "../answerJobsApi"; // load getAnswerJob from our own "answerJobsApi" file
import { generateQuestions, getFollowUp } from "../questionGenApi"; // load generateQuestions, getFollowUp from our own "questionGenApi" file
import { candidateQuestions, nextKinds, orderQuestions, type PickOptions, type PracticeQuestion } from "./questionBank"; // load candidateQuestions, nextKinds, orderQuestions, PickOptions, PracticeQuestion from our own "questionBank" file

interface LocalSessionState { // what is remembered for one session
  session: Session; // the session
  /** Questions asked or ready to ask, in order. */
  questions: PracticeQuestion[]; // the list of questions
  answered: number; // how many are answered
  /** Open-ended sessions: built-in questions not used yet, in the order to ask them. */
  remaining?: PracticeQuestion[]; // built-in questions not used yet
  /** Still asking Gemini for more questions. */
  gemini?: boolean; // is Gemini still writing questions?
} // end of LocalSessionState

// Key kept from earlier versions so sessions in progress can still be resumed.
const KEY = "ie.mock.sessions.v1"; // the name used in the browser's storage
const PROFILE_KEY = (id: string) => `ie.profile.${id}`; // the storage name for the CV text
/** Questions requested from Gemini at a time; the next batch is fetched while the candidate answers. */
const GEMINI_BATCH = 3; // ask Gemini for three questions at once
const FOLLOW_UP_POLL_MS = 500; // wait 500 milliseconds between checks

function load(): Record<string, LocalSessionState> { // read all sessions in progress
  try { // try the steps below and catch any error
    return JSON.parse(localStorage.getItem(KEY) ?? "{}") as Record<string, LocalSessionState>; // turn the saved text into data
  } catch { // if something went wrong
    return {}; // use an empty list if that fails
  } // end of the error handling
} // end of load function

function save(all: Record<string, LocalSessionState>): void { // save all sessions in progress
  try { // try the steps below and catch any error
    localStorage.setItem(KEY, JSON.stringify(all)); // store them as text
  } catch { // if something went wrong
    /* ignore */
  } // end of the error handling
} // end of save function

function getState(sessionId: string): LocalSessionState { // get one session
  const state = load()[sessionId]; // find it by id
  if (!state) throw new Error("This practice session could not be found. It may have been started in another browser."); // stop if it does not exist
  return state; // give it back
} // end of getState function

function putState(sessionId: string, state: LocalSessionState): void { // save one session
  save({ ...load(), [sessionId]: state }); // keep the others and replace this one
} // end of putState function

/**
 * The CV text is needed for every new batch of Gemini questions, so it is kept for this browser tab
 * only (sessionStorage) until the interview ends. It is never written to the saved history.
 */
const profileStore = { // keeps the CV text for this browser tab
  get: (id: string) => { // read it
    try { // try the steps below and catch any error
      return sessionStorage.getItem(PROFILE_KEY(id)) ?? ""; // the saved text, or an empty one
    } catch { // if something went wrong
      return ""; // an empty text if that fails
    } // end of the error handling
  }, // end of get
  set: (id: string, text: string) => { // save it
    try { // try the steps below and catch any error
      sessionStorage.setItem(PROFILE_KEY(id), text); // store the text
    } catch { // if something went wrong
      /* ignore */
    } // end of the error handling
  }, // end of set
  clear: (id: string) => { // delete it
    try { // try the steps below and catch any error
      sessionStorage.removeItem(PROFILE_KEY(id)); // remove the text
    } catch { // if something went wrong
      /* ignore */
    } // end of the error handling
  }, // end of clear
}; // end of profileStore

function toQuestion(sessionId: string, state: LocalSessionState, i: number): Question { // turn a stored question into the form for the page
  const q = state.questions[i]; // the question at this place
  return { // give back these values
    id: `${sessionId}-q${i + 1}`, // an id made of session id and number
    text: q.text, // its text
    topic: q.topic, // its topic
    index: i + 1, // its number, starting at 1
    total: state.session.open_ended ? null : state.questions.length, // null when the interview has no fixed end
    reason: q.reason, // why it was chosen
    key_points: q.key_points, // its key points
    source: q.source ?? "bank", // who wrote it
    follow_up_to: q.follow_up_to, // the question before it, for follow-ups
  }; // end of the returned result
} // end of toQuestion function

/** How many times each question was asked in the sessions saved in this browser. */
function askedBefore(): Map<string, number> { // count how often each question was asked
  const asked = new Map<string, number>(); // an empty list of counts
  for (const record of historyStore.list()) { // go through all saved sessions
    for (const r of record.results) asked.set(r.question.text, (asked.get(r.question.text) ?? 0) + 1); // add one for each question
  } // end of this loop
  return asked; // give back the counts
} // end of askedBefore function

const norm = (t: string) => t.toLowerCase().replace(/[^a-z0-9 ]/g, "").replace(/\s+/g, " ").trim(); // make texts comparable: only small letters and digits

const mainQuestions = (state: LocalSessionState) => state.questions.filter((q) => !q.follow_up_to); // all questions that are not follow-ups

const wait = (ms: number, signal: AbortSignal) => // wait some time, or until stopped
  new Promise<void>((resolve) => { // a promise that ends later
    const timer = setTimeout(resolve, ms); // end it after the time
    signal.addEventListener("abort", () => (clearTimeout(timer), resolve()), { once: true }); // end it at once when stopped
  }); // end of this small function

/** Questions Gemini should not repeat: this session's, then the most recent earlier ones. */
function askedTexts(state: LocalSessionState): string[] { // the texts Gemini must not repeat
  const texts = [...state.questions.map((q) => q.text), ...askedBefore().keys()]; // this session first, then older ones
  return Array.from(new Set(texts)).slice(0, 120); // without doubles, at most 120
} // end of askedTexts function

/** Records a change of question source on the saved session, so the interview page can say why. */
function setNote(sessionId: string, state: LocalSessionState, note: string): void { // save a note about the questions
  state.session = { ...state.session, question_note: note }; // add it to the session
  const record = historyStore.get(sessionId); // the saved session
  if (record) historyStore.save({ ...record, session: { ...record.session, question_note: note } }); // save the note there too
} // end of setNote function

async function geminiBatch(session: Session, profile: string, asked: string[], askedSoFar: number): Promise<PracticeQuestion[]> { // get new questions from Gemini
  const generated = await generateQuestions({ // ask the server
    job_role: session.job_role, // the job role
    experience_level: session.experience_level, // the level
    kinds: nextKinds(session.interview_type, askedSoFar, GEMINI_BATCH), // which kinds are needed next
    profile: profile || undefined, // the CV text, if there is one
    asked, // questions to avoid
    interviewer: session.interviewer, // the interviewer style
  }); // end of generated
  return generated.map((g) => ({ // turn them into our own form
    text: g.text, // the text
    topic: g.topic, // the topic
    kind: g.kind, // the kind
    reason: g.reason || undefined, // why it was chosen
    key_points: g.key_points, // the key points
    source: "gemini" as const, // written by Gemini
  })); // end of the returned result
} // end of geminiBatch function

// One request to Gemini at a time per session; nextQuestion waits for it when the queue is empty.
const inFlight = new Map<string, Promise<void>>(); // requests that are running now

function fetchMoreFromGemini(sessionId: string): Promise<void> { // get more questions, only once at a time
  const running = inFlight.get(sessionId); // is a request running already?
  if (running) return running; // then wait for that one
  const job = (async () => { // start a new request
    const before = getState(sessionId); // the session before the request
    if (!before.gemini) return; // stop if Gemini is not used
    try { // try the steps below and catch any error
      const batch = await geminiBatch(before.session, profileStore.get(sessionId), askedTexts(before), mainQuestions(before).length); // ask for the next questions
      const state = getState(sessionId); // re-read: the candidate may have answered meanwhile
      const seen = new Set(state.questions.map((q) => norm(q.text))); // the questions we already have
      state.questions.push(...batch.filter((q) => !seen.has(norm(q.text)))); // add only new ones
      putState(sessionId, state); // save
    } catch (e) { // if something went wrong
      const state = getState(sessionId); // the session now
      state.gemini = false; // stop using Gemini
      setNote(sessionId, state, `Gemini could not write more questions, so the interview continues with built-in questions. ${ // save a note that explains it
        e instanceof Error ? e.message : ""}`.trim()); // with the reason
      putState(sessionId, state); // save
    } // end of the error handling
  })().finally(() => inFlight.delete(sessionId)); // forget the request when it is done
  inFlight.set(sessionId, job); // remember the running request
  return job; // give it back
} // end of fetchMoreFromGemini function

/** Next unused built-in question (skipping any already asked in this session), or null when none is left. */
function nextFromBank(state: LocalSessionState): PracticeQuestion | null { // take the next built-in question
  const asked = new Set(state.questions.map((q) => norm(q.text))); // the questions already asked
  while (state.remaining && state.remaining.length > 0) { // while some are left
    const q = state.remaining.shift()!; // take the first one
    if (!asked.has(norm(q.text))) return q; // use it if it is new
  } // end of this loop
  return null; // give back nothing
} // end of nextFromBank function

export const localInterviewApi: InterviewApi = { // the interview steps done in the browser
  mode: "local", // marks this version as "local"

  async createSession(body) { // start a new session
    const id = crypto.randomUUID?.() ?? `s-${Date.now()}-${Math.random().toString(36).slice(2)}`; // make a random id
    const profile = body.profile_text?.trim() ?? ""; // the CV text without extra spaces
    const session: Session = { // the new session
      id, // its id
      job_role: body.job_role, // the job role
      experience_level: body.experience_level, // the level
      interview_type: body.interview_type, // the kind of interview
      consent_video_analysis: body.consent_video_analysis, // is camera analysis allowed?
      question_source: "bank", // built-in questions at first
      open_ended: true, // no fixed number of questions
      follow_ups: !body.follow_ups ? undefined : body.gemini_follow_ups ? "gemini" : "local", // who writes the follow-ups, if wanted
      interviewer: body.interviewer, // the interviewer style
    }; // end of session
    const state: LocalSessionState = { session, questions: [], answered: 0 }; // no questions and no answers yet
    const notes: string[] = []; // notes for the user

    if (body.use_gemini) { // did the user choose Gemini?
      try { // try the steps below and catch any error
        state.questions = await geminiBatch(session, profile, askedTexts(state), 0); // get the first questions
        state.gemini = true; // keep using Gemini
        session.question_source = "gemini"; // remember where they come from
        if (profile) profileStore.set(id, profile); // keep the CV text for later questions
      } catch (e) { // if something went wrong
        notes.push(`Gemini could not write questions, so built-in questions are used. ${e instanceof Error ? e.message : ""}`.trim()); // explain why Gemini is not used
      } // end of the error handling
    } // end of this if check

    // The built-in order: the first questions when Gemini is not used, the fallback when it is.
    const opts: PickOptions = { asked: askedBefore() }; // consider what was asked before
    if (profile && !state.gemini) { // is there a CV but no Gemini?
      try { // try the steps below and catch any error
        opts.matches = await matchQuestions(profile, candidateQuestions(body.job_role, true)); // compare the CV with all questions
        session.question_source = "profile"; // remember that questions fit the CV
      } catch (e) { // if something went wrong
        notes.push(`Your CV or job description could not be matched, so questions come from the ${body.job_role} set. ${ // explain why the CV is not used
          e instanceof Error ? e.message : ""}`.trim()); // with the reason
      } // end of the error handling
    } // end of this if check
    state.remaining = orderQuestions(body.job_role, body.interview_type, opts); // put the built-in questions in order
    if (!state.gemini) { // no Gemini?
      const first = nextFromBank(state); // take the first built-in question
      if (first) state.questions.push(first); // add it
    } // end of this if check
    if (notes.length) session.question_note = notes.join(" "); // save the notes
    putState(id, state); // save the state
    return session; // give back the session
  }, // end of this part

  async createRetry(from, question) { // start a session that repeats one question
    const id = crypto.randomUUID?.() ?? `s-${Date.now()}-${Math.random().toString(36).slice(2)}`; // make a random id
    const session: Session = { ...from, id, open_ended: false, is_retry: true, question_note: undefined, follow_ups: undefined }; // a copy of the session with one question
    const repeated: PracticeQuestion = { // the question to repeat
      text: question.text, // the same text
      topic: question.topic, // the same topic
      kind: question.key_points?.kind ?? (from.interview_type === "behavioural" ? "behavioural" : "technical"), // the same kind
      reason: question.reason, // the same reason
      key_points: question.key_points, // the same key points
      source: question.source, // the same writer
      follow_up_to: question.follow_up_to, // the same question before it
    }; // end of repeated
    putState(id, { session, questions: [repeated], answered: 0 }); // save it
    return session; // give back the session
  }, // end of this part

  async nextQuestion(sessionId) { // get the next question
    let state = getState(sessionId); // the state of the session
    if (state.answered >= state.questions.length) { // are all questions answered?
      if (!state.session.open_ended) return null; // the end, if the number is fixed
      if (state.gemini) { // is Gemini used?
        await fetchMoreFromGemini(sessionId); // wait for more questions
        state = getState(sessionId); // read the state again
      } // end of this if check
      if (state.answered >= state.questions.length) { // still no new question?
        const q = nextFromBank(state); // take a built-in one
        if (!q) return null; // every built-in question has been asked
        state.questions.push(q); // add it
        putState(sessionId, state); // save
      } // end of this if check
    } // end of this if check
    // Ask Gemini for the next few while the candidate answers this one.
    if (state.gemini && state.questions.length - state.answered <= 1) void fetchMoreFromGemini(sessionId); // get more in the background when only one is left
    return toQuestion(sessionId, state, state.answered); // give back the question
  }, // end of this part

  async prepareFollowUp(sessionId, question, jobId, signal) { // try to add a follow-up question
    const { session } = getState(sessionId); // the session
    if (!session.follow_ups || !session.open_ended || question.follow_up_to) return false; // not wanted, or it is already a follow-up
    try { // try the steps below and catch any error
      for (;;) { // repeat until the analysis is ready
        if (signal.aborted) return false; // stop when asked to
        const job = await getAnswerJob(jobId, signal); // ask how far it is
        if (job.status === "error") return false; // no follow-up after an error
        if (job.status === "done" || job.answer_score || job.errors.answer_score) break; // the score is ready, or it failed
        await wait(FOLLOW_UP_POLL_MS, signal); // wait a little
      } // end of this loop
      const before = getState(sessionId); // the session now
      const at = before.questions.findIndex((_, n) => `${sessionId}-q${n + 1}` === question.id); // find the place of this question
      const parent = before.questions[at]; // the question itself
      if (!parent) return false; // stop if it was not found
      const followUp = await getFollowUp( // ask the server for a follow-up
        { // the facts the server needs
          job_id: jobId, // the id of the analysis
          job_role: session.job_role, // the job role
          experience_level: session.experience_level, // the level
          kind: parent.kind, // the kind of question
          asked: before.questions.map((q) => q.text).slice(-200), // the last 200 questions, to avoid repeats
          use_gemini: session.follow_ups === "gemini", // may Gemini write it?
          interviewer: session.interviewer, // the interviewer style
        }, // end of this part
        signal, // allows us to stop
      ); // end of followUp
      if (!followUp || signal.aborted) return false; // nothing to ask, or stopped
      const state = getState(sessionId); // re-read: more Gemini questions may have arrived meanwhile
      if (state.answered !== at + 1) return false; // the user has already moved on
      state.questions.splice(state.answered, 0, { // put the follow-up next in the list
        text: followUp.text, // its text
        topic: followUp.topic || parent.topic, // its topic
        kind: parent.kind, // its kind
        key_points: followUp.key_points, // its key points
        source: followUp.source === "gemini" ? "gemini" : "bank", // who wrote it
        follow_up_to: parent.text, // the question before it
      }); // end of the state.questions.splice call
      putState(sessionId, state); // save
      return true; // a follow-up was added
    } catch { // if something went wrong
      return false; // a follow-up is optional: the interview goes on with the next question
    } // end of the error handling
  }, // end of this part

  async submitAnswer(sessionId, questionId, recording) { // save that a question was answered
    if (recording.size === 0) throw new Error("The recording was empty. Record your answer again."); // stop if nothing was recorded
    const all = load(); // all sessions
    const state = all[sessionId]; // this session
    if (!state) throw new Error("This practice session could not be found."); // stop if it does not exist
    const i = state.questions.findIndex((_, n) => `${sessionId}-q${n + 1}` === questionId); // find the place of the question
    if (i < 0) throw new Error("Unknown question."); // stop if it was not found
    state.answered = Math.max(state.answered, i + 1); // count it as answered
    save(all); // save
  }, // end of this part

  async endSession(sessionId) { // end the session
    profileStore.clear(sessionId); // delete the CV text
    const all = load(); // all sessions
    const state = all[sessionId]; // this session
    if (state) { // does it exist?
      state.gemini = false; // stop using Gemini
      // Unanswered questions that were fetched ahead are dropped.
      state.questions = state.questions.slice(0, state.answered); // drop questions that were not answered
      save(all); // save
    } // end of this if check
  }, // end of this part
}; // end of localInterviewApi
