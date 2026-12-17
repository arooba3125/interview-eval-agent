import type { QuestionResult, SessionRecord } from "../domain/types"; // load the types QuestionResult, SessionRecord from our own "types" file

// Sessions are remembered in this browser only. The backend has no endpoint to list
// past sessions yet; when it does, replace these functions with API calls.
//
// Only the user's own sessions are listed: there are no built-in example sessions.

const KEY = "ie.history.v1"; // the name used in the browser's storage

/** Older versions saved demo sessions and sample feedback; keep only the user's own, live fields. */
function clean(record: SessionRecord & { is_sample?: boolean }): SessionRecord | null { // clean one saved session
  if (record.is_sample) return null; // drop old example sessions
  return { // give back these values
    session: record.session, // the session
    camera_enabled: record.camera_enabled, // was the camera on?
    started_at: record.started_at, // when it started
    completed_at: record.completed_at, // when it ended
    results: (record.results ?? []).map((r) => ({ // keep only known parts of each answer
      question: r.question, // the question
      answer_duration_s: r.answer_duration_s, // the length of the answer
      answered_at: r.answered_at, // when it was answered
      ...(r.measured_delivery !== undefined && { measured_delivery: r.measured_delivery }), // how the user spoke, if saved
      ...(r.text_emotion !== undefined && { text_emotion: r.text_emotion }), // the emotions, if saved
      ...(r.answer_score !== undefined && { answer_score: r.answer_score }), // the score, if saved
      ...(r.analysis_job_id !== undefined && { analysis_job_id: r.analysis_job_id }), // the analysis id, if saved
      ...(r.analysis_status !== undefined && { analysis_status: r.analysis_status }), // the analysis state, if saved
      ...(r.analysis_error !== undefined && { analysis_error: r.analysis_error }), // the error text, if saved
    })), // end of results
  }; // end of the returned result
} // end of clean function

function read(): SessionRecord[] { // read all sessions from the browser
  try { // try the steps below and catch any error
    const raw = localStorage.getItem(KEY); // get the saved text
    const parsed = raw ? (JSON.parse(raw) as SessionRecord[]) : []; // turn it into data, or use an empty list
    const records = parsed.map(clean).filter((r): r is SessionRecord => r !== null); // clean every session and drop empty ones
    // One-time clean-up: drop stored sample feedback / demo flags from older versions.
    if (raw && /"feedback"|"is_sample"/.test(raw)) write(records); // save again if old parts were removed
    return records; // give back the sessions
  } catch { // if something went wrong
    return []; // give back an empty list
  } // end of the error handling
} // end of read function

function write(records: SessionRecord[]): void { // save all sessions in the browser
  try { // try the steps below and catch any error
    localStorage.setItem(KEY, JSON.stringify(records)); // store them as text
  } catch { // if something went wrong
    // Storage full or blocked (private mode). History is a convenience, so carry on.
  } // end of the error handling
} // end of write function

export const historyStore = { // the functions other files use
  /** Newest first. */
  list(): SessionRecord[] { // get all sessions
    return read().sort((a, b) => b.started_at.localeCompare(a.started_at)); // newest first
  }, // end of the list call

  get(sessionId: string): SessionRecord | null { // get one session
    return read().find((r) => r.session.id === sessionId) ?? null; // find it by id, or null
  }, // end of the get call

  save(record: SessionRecord): void { // save one session
    write([record, ...read().filter((r) => r.session.id !== record.session.id)]); // put it first and remove its old version
  }, // end of the save call

  appendResult(sessionId: string, result: QuestionResult): void { // add one answered question
    const record = read().find((r) => r.session.id === sessionId); // find the session
    if (!record) return; // stop if it does not exist
    const results = record.results.filter((r) => r.question.id !== result.question.id); // remove an older answer to the same question
    this.save({ ...record, results: [...results, result] }); // save with the new answer
  }, // end of the appendResult call

  /** Adds a result that arrives after the answer was saved (e.g. the text emotion analysis). */
  updateResult(sessionId: string, questionId: string, patch: Partial<QuestionResult>): void { // change parts of one answer
    const record = read().find((r) => r.session.id === sessionId); // find the session
    if (!record) return; // stop if it does not exist
    this.save({ ...record, results: record.results.map((r) => (r.question.id === questionId ? { ...r, ...patch } : r)) }); // change only the answer with this question id
  }, // end of the updateResult call

  complete(sessionId: string): void { // mark a session as finished
    const record = read().find((r) => r.session.id === sessionId); // find the session
    if (record && !record.completed_at) this.save({ ...record, completed_at: new Date().toISOString() }); // save the end time, if there is none yet
  }, // end of the complete call

  remove(sessionId: string): void { // delete one session
    write(read().filter((r) => r.session.id !== sessionId)); // keep all the others
  }, // end of the remove call
}; // end of historyStore
