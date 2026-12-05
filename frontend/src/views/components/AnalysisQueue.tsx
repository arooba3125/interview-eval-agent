import type { AnswerJob, QuestionResult } from "../../domain/types";

const STEP_LABEL: Record<NonNullable<AnswerJob["step"]>, string> = {
  transcription: "Transcribing",
  answer_score: "Scoring key points",
  text_emotion: "Checking wording",
};

/** One answer's analysis state in a few words. */
export function analysisLabel(r: QuestionResult, job?: AnswerJob): { text: string; tone: "done" | "busy" | "wait" | "fail" } {
  if (r.analysis_status === "done") return { text: "Ready", tone: "done" };
  if (r.analysis_status === "error" || r.analysis_status === "lost") return { text: "Not analysed", tone: "fail" };
  if (!r.analysis_job_id) return { text: "Ready", tone: "done" }; // saved by an older version
  if (job?.status === "processing" && job.step) return { text: `${STEP_LABEL[job.step]}…`, tone: "busy" };
  if (job?.status === "queued") return { text: job.answers_ahead ? `Waiting (${job.answers_ahead} ahead)` : "Waiting", tone: "wait" };
  return { text: "Analysing…", tone: "busy" };
}

/** Side-panel card on the interview screen: answers being analysed in the background. */
export default function AnalysisQueue({
  results,
  jobFor,
}: {
  results: QuestionResult[];
  jobFor: (r: QuestionResult) => AnswerJob | undefined;
}) {
  if (results.length === 0) return null;
  const ready = results.filter((r) => r.analysis_status !== "pending").length;
  return (
    <section className="card queue" aria-labelledby="queue-title">
      <div className="queue__head">
        <h2 id="queue-title" className="queue__title">
          Analysis
        </h2>
        <span className="muted small" aria-live="polite">
          {ready} of {results.length} ready
        </span>
      </div>
      <div className="queue__bar" aria-hidden="true">
        <span style={{ width: `${(ready / results.length) * 100}%` }} />
      </div>
      <ol className="queue__list">
        {results.map((r) => {
          const s = analysisLabel(r, jobFor(r));
          return (
            <li key={r.question.id}>
              <span className="queue__q">Answer {r.question.index}</span>
              <span className={`chip chip--${s.tone}`}>
                {s.tone === "busy" && <span className="spinner spinner--xs" aria-hidden="true" />}
                {s.text}
              </span>
            </li>
          );
        })}
      </ol>
      <p className="muted small">You can keep answering. Results appear in the report.</p>
    </section>
  );
}
