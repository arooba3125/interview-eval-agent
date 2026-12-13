import { Link, useNavigate, useParams } from "react-router-dom";
import { usePageTitle } from "../hooks/usePageTitle";
import { useSessionReport } from "../../viewmodels/useSessionReport";
import { useRetryQuestion } from "../../viewmodels/useRetryQuestion";
import type { Question } from "../../domain/types";
import { interviewerNote } from "../../domain/interviewers";
import { EXPERIENCE_LEVELS, INTERVIEW_TYPES, labelFor } from "../../domain/options";
import { formatDuration } from "../../domain/scoring";
import AttemptComparison from "../components/AttemptComparison";
import FeedbackPanel from "../components/FeedbackPanel";
import PracticeNext from "../components/PracticeNext";
import StatusMessage from "../components/StatusMessage";
import StepIndicator from "../components/StepIndicator";
import { analysisLabel } from "../components/AnalysisQueue";

const dateFmt = new Intl.DateTimeFormat(undefined, { dateStyle: "long", timeStyle: "short" });

function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="card stat">
      <span className="stat__label">{label}</span>
      <span className={/^[\d<]/.test(value) ? "stat__big" : "stat__big stat__big--text"}>{value}</span>
      {note && <span className="muted small">{note}</span>}
    </div>
  );
}

/** Share of the reference key points covered, as a ring. */
function CoverageRing({ value, note, fallback }: { value: number | null; note: string; fallback: string }) {
  const pct = value === null ? 0 : Math.round(value * 100);
  return (
    <div className="card coverage">
      <div className="coverage__ring">
        <svg viewBox="0 0 120 120" aria-hidden="true">
          <circle className="coverage__track" cx="60" cy="60" r="52" />
          {pct > 0 && <circle className="coverage__fill" cx="60" cy="60" r="52" pathLength={100} strokeDasharray={`${pct} 100`} />}
        </svg>
        <span className="coverage__value">{value === null ? "–" : `${pct}%`}</span>
      </div>
      <p className="coverage__label">Key points covered</p>
      <p className="muted small">{value === null ? fallback : note}</p>
    </div>
  );
}

// Step 4: what was answered, measured delivery across answers, and a question-by-question review.
export default function SummaryPage() {
  const { sessionId = "" } = useParams();
  const headingRef = usePageTitle("Interview report");
  const vm = useSessionReport(sessionId);
  const retry = useRetryQuestion();
  const navigate = useNavigate();

  if (vm.status === "not-found" || !vm.record) {
    return (
      <div className="narrow stack-lg">
        <h1 ref={headingRef} tabIndex={-1}>
          Report not found
        </h1>
        <StatusMessage
          variant="empty"
          title="There is no report for this session on this device"
          actions={
            <Link to="/history" className="btn btn--primary">
              History
            </Link>
          }
        />
      </div>
    );
  }

  const { record, results, delivery, pending } = vm;
  const s = record.session;

  async function tryAgain(question: Question) {
    const id = await retry.retry(record, question);
    if (id) navigate(`/interview/${id}`);
  }

  const totalTime = results.reduce((t, r) => t + r.answer_duration_s, 0);
  const unmeasured = results.length - pending - delivery.measuredAnswers;
  // Follow-ups ask only for what the first answer missed, so they would pull the average down.
  const followUps = results.filter((r) => r.question.follow_up_to).length;
  const coverages = results
    .filter((r) => !r.question.follow_up_to || s.is_retry)
    .map((r) => r.answer_score?.completeness)
    .filter((c): c is number => typeof c === "number");
  const avgCoverage = coverages.length ? coverages.reduce((a, b) => a + b, 0) / coverages.length : null;
  // Both lists come from the scored answers only; nothing is shown when there is nothing to report.
  const strengths = results
    .flatMap((r) => (r.answer_score?.key_points ?? []).filter((k) => k.covered).slice(0, 2))
    .map((k) => k.display || k.text)
    .slice(0, 4);
  const nextSteps = Array.from(new Set(results.flatMap((r) => (r.answer_score?.suggestions ?? []).slice(0, 2)))).slice(0, 4);
  // While answers are still being analysed, a missing number means "not yet", not "could not".
  const missing = pending > 0 ? "Analysing…" : "Could not calculate";

  return (
    <div className="stack-xl">
      <StepIndicator current={3} />
      <div className="page-head">
        <div>
          <p className="eyebrow">Interview report</p>
          <h1 ref={headingRef} tabIndex={-1}>
            {s.job_role}
          </h1>
          <p className="muted">
            {labelFor(EXPERIENCE_LEVELS, s.experience_level)} · {labelFor(INTERVIEW_TYPES, s.interview_type)}
            {interviewerNote(s.interviewer)} ·{" "}
            <time dateTime={record.started_at}>{dateFmt.format(new Date(record.started_at))}</time>
          </p>
        </div>
        <div className="btn-row no-print">
          <button type="button" className="btn btn--secondary" onClick={() => window.print()}>
            Save as PDF
          </button>
          <Link to="/setup" className="btn btn--primary">
            Practise again
          </Link>
        </div>
      </div>

      {results.length === 0 ? (
        <StatusMessage
          variant="empty"
          title="No answers were submitted"
          actions={
            <Link to="/setup" className="btn btn--primary">
              Start a new interview
            </Link>
          }
        >
          The interview ended before any answer was submitted.
        </StatusMessage>
      ) : (
        <>
          {pending > 0 && (
            <div className="analysing card" role="status" aria-live="polite">
              <span className="spinner" aria-hidden="true" />
              <div className="analysing__body">
                <p className="analysing__title">
                  Analysing your answers: {vm.ready} of {results.length} ready
                </p>
                <p className="muted small">
                  The report fills in as each answer is transcribed and scored. You can stay on this page.
                </p>
                <div className="queue__bar" aria-hidden="true">
                  <span style={{ width: `${(vm.ready / results.length) * 100}%` }} />
                </div>
              </div>
            </div>
          )}

          <section aria-labelledby="overview-title" className="stack-md">
            <div className="section-head">
              <h2 id="overview-title">Overview</h2>
            </div>
            <div className="overview">
              <CoverageRing value={avgCoverage} note={followUps > 0 && !s.is_retry ? "Average across scored answers, without follow-ups" : "Average across scored answers"} fallback={pending > 0 ? "Analysing…" : "Not scored"} />
              <div className="stat-grid">
              <Stat label="Answered" value={vm.totalQuestions ? `${results.length} of ${vm.totalQuestions}` : `${results.length}`} note={`${followUps > 0 && !s.is_retry ? `${followUps} follow-up${followUps === 1 ? "" : "s"} · ` : ""}${formatDuration(totalTime)} of recording`} />
              <Stat
                label="Average pace"
                value={delivery.averagePace === null ? missing : `${delivery.averagePace} wpm`}
              />
              <Stat
                label="Long pauses"
                value={delivery.longPauses === null ? missing : String(delivery.longPauses)}
              />
              <Stat
                label="Filler words"
                value={delivery.fillerWords === null ? missing : String(delivery.fillerWords)}
              />
              </div>
            </div>
            {(strengths.length > 0 || nextSteps.length > 0) && (
              <div className="summary-grid">
                {strengths.length > 0 && (
                  <section className="card summary-list summary-list--strength" aria-labelledby="strengths-title">
                    <h3 id="strengths-title">Points you covered</h3>
                    <ul>
                      {strengths.map((t) => (
                        <li key={t}>{t}</li>
                      ))}
                    </ul>
                  </section>
                )}
                {nextSteps.length > 0 && (
                  <section className="card summary-list summary-list--improve" aria-labelledby="next-title">
                    <h3 id="next-title">Work on next</h3>
                    <ul>
                      {nextSteps.map((t) => (
                        <li key={t}>{t}</li>
                      ))}
                    </ul>
                  </section>
                )}
              </div>
            )}
            {unmeasured > 0 && (
              <p className="muted small">
                {unmeasured} of {results.length} answers could not be measured.
              </p>
            )}
          </section>

          {pending === 0 && <PracticeNext records={vm.allRecords} />}

          <section aria-labelledby="review-title" className="stack-md">
            <h2 id="review-title">Answers</h2>
            <ol className="review-list">
              {results.map((r, i) => {
                const state = analysisLabel(r, vm.jobFor(r));
                const comparison = vm.comparisonFor(r.question.id);
                return (
                <li key={r.question.id}>
                  <details className="card review" open={i === 0}>
                    <summary className="review__summary">
                      <span className="review__num">Q{r.question.index}</span>
                      <span className="review__text">
                        <span className="review__topic">
                          {r.question.follow_up_to ? "Follow-up · " : ""}
                          {r.question.topic}
                        </span>
                        <span className="review__q">{r.question.text}</span>
                      </span>
                      <span className="review__score">
                        {state.tone !== "done" && (
                          <span className={`chip chip--${state.tone}`}>
                            {state.tone === "busy" && <span className="spinner spinner--xs" aria-hidden="true" />}
                            {state.text}
                          </span>
                        )}
                        {r.answer_score?.key_points.length ? (
                          <span className="review__points">
                            {r.answer_score.key_points.filter((k) => k.level === "core" && k.covered).length}/
                            {r.answer_score.key_points.filter((k) => k.level === "core").length} points
                          </span>
                        ) : null}
                        {formatDuration(r.answer_duration_s)}
                      </span>
                    </summary>
                    <div className="review__body stack-lg">
                      {r.question.follow_up_to && (
                        <p className="muted small">Follow-up to: {r.question.follow_up_to}</p>
                      )}
                      {comparison && <AttemptComparison {...comparison} />}
                      {r.analysis_status === "pending" ? (
                        <StatusMessage variant="loading" title={`${state.text} This answer will appear here when it is ready.`} compact />
                      ) : r.analysis_status === "error" || r.analysis_status === "lost" ? (
                        <StatusMessage variant="error" title="This answer could not be analysed" compact>
                          {r.analysis_error}
                        </StatusMessage>
                      ) : (
                        <FeedbackPanel
                          headingLevel={4}
                          transcript={vm.transcriptFor(r)}
                          measuredDelivery={r.measured_delivery}
                          storedTextEmotion={r.text_emotion ?? null}
                          storedAnswerScore={r.answer_score ?? null}
                        />
                      )}
                      {retry.canRetry && r.analysis_status !== "pending" && (
                        <div className="btn-row btn-row--start no-print">
                          <button type="button" className="btn btn--primary" onClick={() => void tryAgain(r.question)}>
                            Try this question again
                          </button>
                          {retry.error && <p className="field__error">{retry.error}</p>}
                        </div>
                      )}
                    </div>
                  </details>
                </li>
                );
              })}
            </ol>
          </section>
        </>
      )}

      <div className="btn-row btn-row--start no-print">
        <Link to="/history" className="btn btn--ghost">
          Back to history
        </Link>
      </div>
    </div>
  );
}
