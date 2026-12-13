// Local implementation of InterviewApi: sessions and questions run in the browser. It produces no
// feedback or scores: every result shown in the app comes from the live models in the backend.
//
// Sessions continue until the candidate ends them. Questions come from one of:
// - Gemini (through the backend), written for the role and CV a few at a time, with key points;
// - the built-in bank, ordered by how well each question matches the CV (or randomly, not asked
//   before first). The bank is also the fallback when Gemini is unavailable.
// After an answer, a follow-up question can be put in front of the next one (prepareFollowUp).

import type { InterviewApi } from "../interviewApi";
import type { Question, Session } from "../../domain/types";
import { historyStore } from "../historyStore";
import { matchQuestions } from "../questionMatchApi";
import { getAnswerJob } from "../answerJobsApi";
import { generateQuestions, getFollowUp } from "../questionGenApi";
import { candidateQuestions, nextKinds, orderQuestions, type PickOptions, type PracticeQuestion } from "./questionBank";

interface LocalSessionState {
  session: Session;
  /** Questions asked or ready to ask, in order. */
  questions: PracticeQuestion[];
  answered: number;
  /** Open-ended sessions: built-in questions not used yet, in the order to ask them. */
  remaining?: PracticeQuestion[];
  /** Still asking Gemini for more questions. */
  gemini?: boolean;
}

// Key kept from earlier versions so sessions in progress can still be resumed.
const KEY = "ie.mock.sessions.v1";
const PROFILE_KEY = (id: string) => `ie.profile.${id}`;
/** Questions requested from Gemini at a time; the next batch is fetched while the candidate answers. */
const GEMINI_BATCH = 3;
const FOLLOW_UP_POLL_MS = 500;

function load(): Record<string, LocalSessionState> {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? "{}") as Record<string, LocalSessionState>;
  } catch {
    return {};
  }
}

function save(all: Record<string, LocalSessionState>): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(all));
  } catch {
    /* ignore */
  }
}

function getState(sessionId: string): LocalSessionState {
  const state = load()[sessionId];
  if (!state) throw new Error("This practice session could not be found. It may have been started in another browser.");
  return state;
}

function putState(sessionId: string, state: LocalSessionState): void {
  save({ ...load(), [sessionId]: state });
}

/**
 * The CV text is needed for every new batch of Gemini questions, so it is kept for this browser tab
 * only (sessionStorage) until the interview ends. It is never written to the saved history.
 */
const profileStore = {
  get: (id: string) => {
    try {
      return sessionStorage.getItem(PROFILE_KEY(id)) ?? "";
    } catch {
      return "";
    }
  },
  set: (id: string, text: string) => {
    try {
      sessionStorage.setItem(PROFILE_KEY(id), text);
    } catch {
      /* ignore */
    }
  },
  clear: (id: string) => {
    try {
      sessionStorage.removeItem(PROFILE_KEY(id));
    } catch {
      /* ignore */
    }
  },
};

function toQuestion(sessionId: string, state: LocalSessionState, i: number): Question {
  const q = state.questions[i];
  return {
    id: `${sessionId}-q${i + 1}`,
    text: q.text,
    topic: q.topic,
    index: i + 1,
    total: state.session.open_ended ? null : state.questions.length,
    reason: q.reason,
    key_points: q.key_points,
    source: q.source ?? "bank",
    follow_up_to: q.follow_up_to,
  };
}

/** How many times each question was asked in the sessions saved in this browser. */
function askedBefore(): Map<string, number> {
  const asked = new Map<string, number>();
  for (const record of historyStore.list()) {
    for (const r of record.results) asked.set(r.question.text, (asked.get(r.question.text) ?? 0) + 1);
  }
  return asked;
}

const norm = (t: string) => t.toLowerCase().replace(/[^a-z0-9 ]/g, "").replace(/\s+/g, " ").trim();

const mainQuestions = (state: LocalSessionState) => state.questions.filter((q) => !q.follow_up_to);

const wait = (ms: number, signal: AbortSignal) =>
  new Promise<void>((resolve) => {
    const timer = setTimeout(resolve, ms);
    signal.addEventListener("abort", () => (clearTimeout(timer), resolve()), { once: true });
  });

/** Questions Gemini should not repeat: this session's, then the most recent earlier ones. */
function askedTexts(state: LocalSessionState): string[] {
  const texts = [...state.questions.map((q) => q.text), ...askedBefore().keys()];
  return Array.from(new Set(texts)).slice(0, 120);
}

/** Records a change of question source on the saved session, so the interview page can say why. */
function setNote(sessionId: string, state: LocalSessionState, note: string): void {
  state.session = { ...state.session, question_note: note };
  const record = historyStore.get(sessionId);
  if (record) historyStore.save({ ...record, session: { ...record.session, question_note: note } });
}

async function geminiBatch(session: Session, profile: string, asked: string[], askedSoFar: number): Promise<PracticeQuestion[]> {
  const generated = await generateQuestions({
    job_role: session.job_role,
    experience_level: session.experience_level,
    kinds: nextKinds(session.interview_type, askedSoFar, GEMINI_BATCH),
    profile: profile || undefined,
    asked,
    interviewer: session.interviewer,
  });
  return generated.map((g) => ({
    text: g.text,
    topic: g.topic,
    kind: g.kind,
    reason: g.reason || undefined,
    key_points: g.key_points,
    source: "gemini" as const,
  }));
}

// One request to Gemini at a time per session; nextQuestion waits for it when the queue is empty.
const inFlight = new Map<string, Promise<void>>();

function fetchMoreFromGemini(sessionId: string): Promise<void> {
  const running = inFlight.get(sessionId);
  if (running) return running;
  const job = (async () => {
    const before = getState(sessionId);
    if (!before.gemini) return;
    try {
      const batch = await geminiBatch(before.session, profileStore.get(sessionId), askedTexts(before), mainQuestions(before).length);
      const state = getState(sessionId); // re-read: the candidate may have answered meanwhile
      const seen = new Set(state.questions.map((q) => norm(q.text)));
      state.questions.push(...batch.filter((q) => !seen.has(norm(q.text))));
      putState(sessionId, state);
    } catch (e) {
      const state = getState(sessionId);
      state.gemini = false;
      setNote(sessionId, state, `Gemini could not write more questions, so the interview continues with built-in questions. ${
        e instanceof Error ? e.message : ""}`.trim());
      putState(sessionId, state);
    }
  })().finally(() => inFlight.delete(sessionId));
  inFlight.set(sessionId, job);
  return job;
}

/** Next unused built-in question (skipping any already asked in this session), or null when none is left. */
function nextFromBank(state: LocalSessionState): PracticeQuestion | null {
  const asked = new Set(state.questions.map((q) => norm(q.text)));
  while (state.remaining && state.remaining.length > 0) {
    const q = state.remaining.shift()!;
    if (!asked.has(norm(q.text))) return q;
  }
  return null;
}

export const localInterviewApi: InterviewApi = {
  mode: "local",

  async createSession(body) {
    const id = crypto.randomUUID?.() ?? `s-${Date.now()}-${Math.random().toString(36).slice(2)}`;
    const profile = body.profile_text?.trim() ?? "";
    const session: Session = {
      id,
      job_role: body.job_role,
      experience_level: body.experience_level,
      interview_type: body.interview_type,
      consent_video_analysis: body.consent_video_analysis,
      question_source: "bank",
      open_ended: true,
      follow_ups: !body.follow_ups ? undefined : body.gemini_follow_ups ? "gemini" : "local",
      interviewer: body.interviewer,
    };
    const state: LocalSessionState = { session, questions: [], answered: 0 };
    const notes: string[] = [];

    if (body.use_gemini) {
      try {
        state.questions = await geminiBatch(session, profile, askedTexts(state), 0);
        state.gemini = true;
        session.question_source = "gemini";
        if (profile) profileStore.set(id, profile);
      } catch (e) {
        notes.push(`Gemini could not write questions, so built-in questions are used. ${e instanceof Error ? e.message : ""}`.trim());
      }
    }

    // The built-in order: the first questions when Gemini is not used, the fallback when it is.
    const opts: PickOptions = { asked: askedBefore() };
    if (profile && !state.gemini) {
      try {
        opts.matches = await matchQuestions(profile, candidateQuestions(body.job_role, true));
        session.question_source = "profile";
      } catch (e) {
        notes.push(`Your CV or job description could not be matched, so questions come from the ${body.job_role} set. ${
          e instanceof Error ? e.message : ""}`.trim());
      }
    }
    state.remaining = orderQuestions(body.job_role, body.interview_type, opts);
    if (!state.gemini) {
      const first = nextFromBank(state);
      if (first) state.questions.push(first);
    }
    if (notes.length) session.question_note = notes.join(" ");
    putState(id, state);
    return session;
  },

  async createRetry(from, question) {
    const id = crypto.randomUUID?.() ?? `s-${Date.now()}-${Math.random().toString(36).slice(2)}`;
    const session: Session = { ...from, id, open_ended: false, is_retry: true, question_note: undefined, follow_ups: undefined };
    const repeated: PracticeQuestion = {
      text: question.text,
      topic: question.topic,
      kind: question.key_points?.kind ?? (from.interview_type === "behavioural" ? "behavioural" : "technical"),
      reason: question.reason,
      key_points: question.key_points,
      source: question.source,
      follow_up_to: question.follow_up_to,
    };
    putState(id, { session, questions: [repeated], answered: 0 });
    return session;
  },

  async nextQuestion(sessionId) {
    let state = getState(sessionId);
    if (state.answered >= state.questions.length) {
      if (!state.session.open_ended) return null;
      if (state.gemini) {
        await fetchMoreFromGemini(sessionId);
        state = getState(sessionId);
      }
      if (state.answered >= state.questions.length) {
        const q = nextFromBank(state);
        if (!q) return null; // every built-in question has been asked
        state.questions.push(q);
        putState(sessionId, state);
      }
    }
    // Ask Gemini for the next few while the candidate answers this one.
    if (state.gemini && state.questions.length - state.answered <= 1) void fetchMoreFromGemini(sessionId);
    return toQuestion(sessionId, state, state.answered);
  },

  async prepareFollowUp(sessionId, question, jobId, signal) {
    const { session } = getState(sessionId);
    if (!session.follow_ups || !session.open_ended || question.follow_up_to) return false;
    try {
      for (;;) {
        if (signal.aborted) return false;
        const job = await getAnswerJob(jobId, signal);
        if (job.status === "error") return false;
        if (job.status === "done" || job.answer_score || job.errors.answer_score) break;
        await wait(FOLLOW_UP_POLL_MS, signal);
      }
      const before = getState(sessionId);
      const at = before.questions.findIndex((_, n) => `${sessionId}-q${n + 1}` === question.id);
      const parent = before.questions[at];
      if (!parent) return false;
      const followUp = await getFollowUp(
        {
          job_id: jobId,
          job_role: session.job_role,
          experience_level: session.experience_level,
          kind: parent.kind,
          asked: before.questions.map((q) => q.text).slice(-200),
          use_gemini: session.follow_ups === "gemini",
          interviewer: session.interviewer,
        },
        signal,
      );
      if (!followUp || signal.aborted) return false;
      const state = getState(sessionId); // re-read: more Gemini questions may have arrived meanwhile
      if (state.answered !== at + 1) return false;
      state.questions.splice(state.answered, 0, {
        text: followUp.text,
        topic: followUp.topic || parent.topic,
        kind: parent.kind,
        key_points: followUp.key_points,
        source: followUp.source === "gemini" ? "gemini" : "bank",
        follow_up_to: parent.text,
      });
      putState(sessionId, state);
      return true;
    } catch {
      return false; // a follow-up is optional: the interview goes on with the next question
    }
  },

  async submitAnswer(sessionId, questionId, recording) {
    if (recording.size === 0) throw new Error("The recording was empty. Record your answer again.");
    const all = load();
    const state = all[sessionId];
    if (!state) throw new Error("This practice session could not be found.");
    const i = state.questions.findIndex((_, n) => `${sessionId}-q${n + 1}` === questionId);
    if (i < 0) throw new Error("Unknown question.");
    state.answered = Math.max(state.answered, i + 1);
    save(all);
  },

  async endSession(sessionId) {
    profileStore.clear(sessionId);
    const all = load();
    const state = all[sessionId];
    if (state) {
      state.gemini = false;
      // Unanswered questions that were fetched ahead are dropped.
      state.questions = state.questions.slice(0, state.answered);
      save(all);
    }
  },
};
