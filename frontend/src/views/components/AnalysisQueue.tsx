import type { AnswerJob, QuestionResult } from "../../domain/types"; // load the types AnswerJob, QuestionResult from our own "types" file

const STEP_LABEL: Record<NonNullable<AnswerJob["step"]>, string> = { // the text for each step of the analysis
  transcription: "Transcribing", // speech to text is running
  answer_score: "Scoring key points", // the content is being scored
  text_emotion: "Checking wording", // the emotions are being found
}; // end of STEP_LABEL

/** One answer's analysis state in a few words. */
export function analysisLabel(r: QuestionResult, job?: AnswerJob): { text: string; tone: "done" | "busy" | "wait" | "fail" } { // choose the text and colour for one answer
  if (r.analysis_status === "done") return { text: "Ready", tone: "done" }; // all done
  if (r.analysis_status === "error" || r.analysis_status === "lost") return { text: "Not analysed", tone: "fail" }; // it failed
  if (!r.analysis_job_id) return { text: "Ready", tone: "done" }; // saved by an older version
  if (job?.status === "processing" && job.step) return { text: `${STEP_LABEL[job.step]}…`, tone: "busy" }; // show the step that is running
  if (job?.status === "queued") return { text: job.answers_ahead ? `Waiting (${job.answers_ahead} ahead)` : "Waiting", tone: "wait" }; // show how many are waiting before it
  return { text: "Analysing…", tone: "busy" }; // the general text while it runs
} // end of analysisLabel function

/** Side-panel card on the interview screen: answers being analysed in the background. */
export default function AnalysisQueue({ // the box that shows how far the analysis is
  results, // all answers so far
  jobFor, // gets the analysis of an answer
}: { // end of the inputs of AnalysisQueue function; the body starts
  results: QuestionResult[]; // a list of answers
  jobFor: (r: QuestionResult) => AnswerJob | undefined; // a function that finds the analysis
}) { // end of the input types
  if (results.length === 0) return null; // show nothing without answers
  const ready = results.filter((r) => r.analysis_status !== "pending").length; // count the finished ones
  return ( // return what to show on screen
    <section className="card queue" aria-labelledby="queue-title">{/* the box */}
      <div className="queue__head">{/* its top row */}
        <h2 id="queue-title" className="queue__title">{/* its heading */}
          Analysis{/* the heading text */}
        </h2>{/* end of the "queue__title" part */}
        <span className="muted small" aria-live="polite">{/* the counter, also read by screen readers */}
          {ready} of {results.length} ready{/* for example "2 of 3 ready" */}
        </span>{/* end of the "muted" part */}
      </div>{/* end of the "queue__head" part */}
      <div className="queue__bar" aria-hidden="true">{/* the progress bar */}
        <span style={{ width: `${(ready / results.length) * 100}%` }} />{/* its width shows how much is done */}
      </div>{/* end of the "queue__bar" part */}
      <ol className="queue__list">{/* the list of answers */}
        {results.map((r) => { // one row for each answer
          const s = analysisLabel(r, jobFor(r)); // its text and colour
          return ( // return what to show on screen
            <li key={r.question.id}>{/* the row */}
              <span className="queue__q">Answer {r.question.index}</span>{/* the number of the answer */}
              <span className={`chip chip--${s.tone}`}>{/* the small label */}
                {s.tone === "busy" && <span className="spinner spinner--xs" aria-hidden="true" />}{/* a turning circle while it runs */}
                {s.text}{/* the text of the label */}
              </span>{/* end of this span element */}
            </li> // end of this li element
          ); // end of the returned result
        })}{/* end of this list */}
      </ol>{/* end of the "queue__list" part */}
      <p className="muted small">You can keep answering. Results appear in the report.</p>{/* a short note for the user */}
    </section> // end of the "card" part
  ); // end of the returned result
} // end of this part
