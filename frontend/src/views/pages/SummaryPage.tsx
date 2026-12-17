import { Link, useNavigate, useParams } from "react-router-dom"; // load Link, useNavigate, useParams from page navigation tools
import { usePageTitle } from "../hooks/usePageTitle"; // load usePageTitle from our own "usePageTitle" file
import { useSessionReport } from "../../viewmodels/useSessionReport"; // load useSessionReport from our own "useSessionReport" file
import { useRetryQuestion } from "../../viewmodels/useRetryQuestion"; // load useRetryQuestion from our own "useRetryQuestion" file
import type { Question } from "../../domain/types"; // load the type Question from our own "types" file
import { interviewerNote } from "../../domain/interviewers"; // load interviewerNote from our own "interviewers" file
import { EXPERIENCE_LEVELS, INTERVIEW_TYPES, labelFor } from "../../domain/options"; // load EXPERIENCE_LEVELS, INTERVIEW_TYPES, labelFor from our own "options" file
import { formatDuration } from "../../domain/scoring"; // load formatDuration from our own "scoring" file
import AttemptComparison from "../components/AttemptComparison"; // load AttemptComparison from our own "AttemptComparison" file
import FeedbackPanel from "../components/FeedbackPanel"; // load FeedbackPanel from our own "FeedbackPanel" file
import PracticeNext from "../components/PracticeNext"; // load PracticeNext from our own "PracticeNext" file
import StatusMessage from "../components/StatusMessage"; // load StatusMessage from our own "StatusMessage" file
import StepIndicator from "../components/StepIndicator"; // load StepIndicator from our own "StepIndicator" file
import { analysisLabel } from "../components/AnalysisQueue"; // load analysisLabel from our own "AnalysisQueue" file

const dateFmt = new Intl.DateTimeFormat(undefined, { dateStyle: "long", timeStyle: "short" }); // how date and time are written

function Stat({ label, value, note }: { label: string; value: string; note?: string }) { // a small box with one number
  return ( // return what to show on screen
    <div className="card stat">{/* the box */}
      <span className="stat__label">{label}</span>{/* the name of the number */}
      <span className={/^[\d<]/.test(value) ? "stat__big" : "stat__big stat__big--text"}>{value}</span>{/* the value; words are written smaller than numbers */}
      {note && <span className="muted small">{note}</span>}{/* a small note, if there is one */}
    </div> // end of the "card" part
  ); // end of the returned result
} // end of Stat function

/** Share of the reference key points covered, as a ring. */
function CoverageRing({ value, note, fallback }: { value: number | null; note: string; fallback: string }) { // the ring that shows the covered key points
  const pct = value === null ? 0 : Math.round(value * 100); // the share in percent
  return ( // return what to show on screen
    <div className="card coverage">{/* the box */}
      <div className="coverage__ring">{/* the place for the ring */}
        <svg viewBox="0 0 120 120" aria-hidden="true">{/* the drawing */}
          <circle className="coverage__track" cx="60" cy="60" r="52" />{/* the grey circle behind */}
          {pct > 0 && <circle className="coverage__fill" cx="60" cy="60" r="52" pathLength={100} strokeDasharray={`${pct} 100`} />}{/* the coloured part; its length is the percent */}
        </svg>{/* end of this svg element */}
        <span className="coverage__value">{value === null ? "–" : `${pct}%`}</span>{/* the number in the middle */}
      </div>{/* end of the "coverage__ring" part */}
      <p className="coverage__label">Key points covered</p>{/* the name */}
      <p className="muted small">{value === null ? fallback : note}</p>{/* a note, or why there is no number */}
    </div> // end of the "card" part
  ); // end of the returned result
} // end of CoverageRing function

// Step 4: what was answered, measured delivery across answers, and a question-by-question review.
export default function SummaryPage() { // the report page
  const { sessionId = "" } = useParams(); // the id from the address
  const headingRef = usePageTitle("Interview report"); // the title of the page
  const vm = useSessionReport(sessionId); // the data of the report
  const retry = useRetryQuestion(); // the function to repeat a question
  const navigate = useNavigate(); // lets us change the page

  if (vm.status === "not-found" || !vm.record) { // was the session not found?
    return ( // return what to show on screen
      <div className="narrow stack-lg">{/* a narrow page */}
        <h1 ref={headingRef} tabIndex={-1}>{/* the main heading of the page */}
          Report not found{/* the heading text */}
        </h1>{/* end of this h1 element */}
        <StatusMessage // show a message box
          variant="empty" // in the empty style
          title="There is no report for this session on this device" // the title of the message
          actions={ // buttons shown with the message
            <Link to="/history" className="btn btn--primary">{/* a link to the history page */}
              History{/* the link text */}
            </Link> // end of the "btn" part
          } // end of actions
        />{/* end of this StatusMessage element */}
      </div> // end of the "narrow" part
    ); // end of the returned result
  } // end of this if check

  const { record, results, delivery, pending } = vm; // the parts of the report
  const s = record.session; // short name for the session

  async function tryAgain(question: Question) { // repeat a question
    const id = await retry.retry(record, question); // make a new session for it
    if (id) navigate(`/interview/${id}`); // open it
  } // end of tryAgain function

  const totalTime = results.reduce((t, r) => t + r.answer_duration_s, 0); // the length of all answers together
  const unmeasured = results.length - pending - delivery.measuredAnswers; // how many could not be measured
  // Follow-ups ask only for what the first answer missed, so they would pull the average down.
  const followUps = results.filter((r) => r.question.follow_up_to).length; // the number of follow-ups
  const coverages = results // the covered share of each answer
    .filter((r) => !r.question.follow_up_to || s.is_retry) // without follow-ups
    .map((r) => r.answer_score?.completeness) // take the share from the score
    .filter((c): c is number => typeof c === "number"); // only real numbers
  const avgCoverage = coverages.length ? coverages.reduce((a, b) => a + b, 0) / coverages.length : null; // the average
  // Both lists come from the scored answers only; nothing is shown when there is nothing to report.
  const strengths = results // the points the user covered
    .flatMap((r) => (r.answer_score?.key_points ?? []).filter((k) => k.covered).slice(0, 2)) // at most two from each answer
    .map((k) => k.display || k.text) // their text
    .slice(0, 4); // at most four
  const nextSteps = Array.from(new Set(results.flatMap((r) => (r.answer_score?.suggestions ?? []).slice(0, 2)))).slice(0, 4); // at most four different pieces of advice
  // While answers are still being analysed, a missing number means "not yet", not "could not".
  const missing = pending > 0 ? "Analysing…" : "Could not calculate"; // the text for a missing number

  return ( // return what to show on screen
    <div className="stack-xl">{/* the page */}
      <StepIndicator current={3} />{/* step 4 of 4 */}
      <div className="page-head">{/* the top of the page */}
        <div>{/* a box to group content */}
          <p className="eyebrow">Interview report</p>{/* the small line above */}
          <h1 ref={headingRef} tabIndex={-1}>{/* the main heading of the page */}
            {s.job_role}{/* the job role is the heading */}
          </h1>{/* end of this h1 element */}
          <p className="muted">{/* the line with details */}
            {labelFor(EXPERIENCE_LEVELS, s.experience_level)} · {labelFor(INTERVIEW_TYPES, s.interview_type)}{/* level and kind of interview */}
            {interviewerNote(s.interviewer)} ·{" "}{/* the interviewer style */}
            <time dateTime={record.started_at}>{dateFmt.format(new Date(record.started_at))}</time>{/* date and time */}
          </p>{/* end of the "muted" part */}
        </div>{/* end of this div element */}
        <div className="btn-row no-print">{/* the buttons; not printed */}
          <button type="button" className="btn btn--secondary" onClick={() => window.print()}>{/* opens the print window, which can save a PDF */}
            Save as PDF{/* the button text */}
          </button>{/* end of the "btn" part */}
          <Link to="/setup" className="btn btn--primary">{/* a link to the setup page */}
            Practise again{/* the link text */}
          </Link>{/* end of the "btn" part */}
        </div>{/* end of the "btn-row" part */}
      </div>{/* end of the "page-head" part */}

      {results.length === 0 ? ( // were no answers given?
        <StatusMessage // show a message box
          variant="empty" // in the empty style
          title="No answers were submitted" // the title of the message
          actions={ // buttons shown with the message
            <Link to="/setup" className="btn btn--primary">{/* a link to the setup page */}
              Start a new interview{/* the link text */}
            </Link> // end of the "btn" part
          } // end of actions
        >{/* end of this StatusMessage element */}
          The interview ended before any answer was submitted.{/* the explanation */}
        </StatusMessage> // end of this StatusMessage element
      ) : ( // otherwise show this
        <>{/* group of elements without an extra box */}
          {pending > 0 && ( // are some answers still being analysed?
            <div className="analysing card" role="status" aria-live="polite">{/* the box that says so */}
              <span className="spinner" aria-hidden="true" />{/* a turning circle */}
              <div className="analysing__body">{/* the text side */}
                <p className="analysing__title">{/* the title */}
                  Analysing your answers: {vm.ready} of {results.length} ready{/* for example "2 of 3 ready" */}
                </p>{/* end of the "analysing__title" part */}
                <p className="muted small">{/* the explanation */}
                  The report fills in as each answer is transcribed and scored. You can stay on this page.{/* the user can wait here */}
                </p>{/* end of the "muted" part */}
                <div className="queue__bar" aria-hidden="true">{/* the progress bar */}
                  <span style={{ width: `${(vm.ready / results.length) * 100}%` }} />{/* its width shows how much is done */}
                </div>{/* end of the "queue__bar" part */}
              </div>{/* end of the "analysing__body" part */}
            </div> // end of the "analysing" part
          )}{/* end of this optional part */}

          <section aria-labelledby="overview-title" className="stack-md">{/* the overview */}
            <div className="section-head">{/* its top row */}
              <h2 id="overview-title">Overview</h2>{/* its heading */}
            </div>{/* end of the "section-head" part */}
            <div className="overview">{/* the ring and the numbers */}
              <CoverageRing value={avgCoverage} note={followUps > 0 && !s.is_retry ? "Average across scored answers, without follow-ups" : "Average across scored answers"} fallback={pending > 0 ? "Analysing…" : "Not scored"} />{/* the ring with the average */}
              <div className="stat-grid">{/* the small boxes */}
              <Stat label="Answered" value={vm.totalQuestions ? `${results.length} of ${vm.totalQuestions}` : `${results.length}`} note={`${followUps > 0 && !s.is_retry ? `${followUps} follow-up${followUps === 1 ? "" : "s"} · ` : ""}${formatDuration(totalTime)} of recording`} />{/* number and length of the answers */}
              <Stat // box for the speed
                label="Average pace" // its name
                value={delivery.averagePace === null ? missing : `${delivery.averagePace} wpm`} // its value
              />{/* end of this Stat element */}
              <Stat // box for the long pauses
                label="Long pauses" // its name
                value={delivery.longPauses === null ? missing : String(delivery.longPauses)} // its value
              />{/* end of this Stat element */}
              <Stat // box for the filler words
                label="Filler words" // its name
                value={delivery.fillerWords === null ? missing : String(delivery.fillerWords)} // its value
              />{/* end of this Stat element */}
              </div>{/* end of this Stat element */}
            </div>{/* end of the "overview" part */}
            {(strengths.length > 0 || nextSteps.length > 0) && ( // is there anything to list?
              <div className="summary-grid">{/* the two lists side by side */}
                {strengths.length > 0 && ( // were any points covered?
                  <section className="card summary-list summary-list--strength" aria-labelledby="strengths-title">{/* the box for them */}
                    <h3 id="strengths-title">Points you covered</h3>{/* its heading */}
                    <ul>{/* start a bullet list */}
                      {strengths.map((t) => ( // go through the points
                        <li key={t}>{t}</li> // one point
                      ))}{/* end of this list */}
                    </ul>{/* end of this ul element */}
                  </section> // end of the "card" part
                )}{/* end of this optional part */}
                {nextSteps.length > 0 && ( // is there any advice?
                  <section className="card summary-list summary-list--improve" aria-labelledby="next-title">{/* the box for it */}
                    <h3 id="next-title">Work on next</h3>{/* its heading */}
                    <ul>{/* start a bullet list */}
                      {nextSteps.map((t) => ( // go through the advice
                        <li key={t}>{t}</li> // one advice
                      ))}{/* end of this list */}
                    </ul>{/* end of this ul element */}
                  </section> // end of the "card" part
                )}{/* end of this optional part */}
              </div> // end of the "summary-grid" part
            )}{/* end of this part */}
            {unmeasured > 0 && ( // could some answers not be measured?
              <p className="muted small">{/* a short note */}
                {unmeasured} of {results.length} answers could not be measured.{/* how many */}
              </p> // end of the "muted" part
            )}{/* end of this optional part */}
          </section>{/* end of the "stack-md" part */}

          {pending === 0 && <PracticeNext records={vm.allRecords} />}{/* the advice, when everything is ready */}

          <section aria-labelledby="review-title" className="stack-md">{/* the part with all answers */}
            <h2 id="review-title">Answers</h2>{/* its heading */}
            <ol className="review-list">{/* the list */}
              {results.map((r, i) => { // go through the answers
                const state = analysisLabel(r, vm.jobFor(r)); // its state
                const comparison = vm.comparisonFor(r.question.id); // the comparison with the last try
                return ( // return what to show on screen
                <li key={r.question.id}>{/* one answer */}
                  <details className="card review" open={i === 0}>{/* a part that can be opened; the first is open */}
                    <summary className="review__summary">{/* the line that is always seen */}
                      <span className="review__num">Q{r.question.index}</span>{/* the number of the question */}
                      <span className="review__text">{/* the text part */}
                        <span className="review__topic">{/* the small line above */}
                          {r.question.follow_up_to ? "Follow-up · " : ""}{/* says if it is a follow-up */}
                          {r.question.topic}{/* the topic */}
                        </span>{/* end of the "review__topic" part */}
                        <span className="review__q">{r.question.text}</span>{/* the question */}
                      </span>{/* end of the "review__text" part */}
                      <span className="review__score">{/* the right side */}
                        {state.tone !== "done" && ( // is it not ready?
                          <span className={`chip chip--${state.tone}`}>{/* a small label */}
                            {state.tone === "busy" && <span className="spinner spinner--xs" aria-hidden="true" />}{/* a turning circle while it runs */}
                            {state.text}{/* the text of the label */}
                          </span> // end of this span element
                        )}{/* end of this optional part */}
                        {r.answer_score?.key_points.length ? ( // are there key points?
                          <span className="review__points">{/* the counter */}
                            {r.answer_score.key_points.filter((k) => k.level === "core" && k.covered).length}/{/* the covered main points */}
                            {r.answer_score.key_points.filter((k) => k.level === "core").length} points{/* all main points */}
                          </span> // end of the "review__points" part
                        ) : null}{/* otherwise show nothing */}
                        {formatDuration(r.answer_duration_s)}{/* the length of the answer */}
                      </span>{/* end of the "review__score" part */}
                    </summary>{/* end of the "review__summary" part */}
                    <div className="review__body stack-lg">{/* the part that opens */}
                      {r.question.follow_up_to && ( // is it a follow-up?
                        <p className="muted small">Follow-up to: {r.question.follow_up_to}</p> // show the first question
                      )}{/* end of this optional part */}
                      {comparison && <AttemptComparison {...comparison} />}{/* show the comparison, if there is one */}
                      {r.analysis_status === "pending" ? ( // is it still being analysed?
                        <StatusMessage variant="loading" title={`${state.text} This answer will appear here when it is ready.`} compact /> // say so
                      ) : r.analysis_status === "error" || r.analysis_status === "lost" ? ( // did it fail?
                        <StatusMessage variant="error" title="This answer could not be analysed" compact>{/* show the problem */}
                          {r.analysis_error}{/* the reason */}
                        </StatusMessage> // end of this StatusMessage element
                      ) : ( // otherwise show this
                        <FeedbackPanel // all feedback for this answer
                          headingLevel={4} // smaller headings
                          transcript={vm.transcriptFor(r)} // the spoken text
                          measuredDelivery={r.measured_delivery} // how the user spoke
                          storedTextEmotion={r.text_emotion ?? null} // the emotions
                          storedAnswerScore={r.answer_score ?? null} // the score
                        /> // end of this FeedbackPanel element
                      )}{/* end of this part */}
                      {retry.canRetry && r.analysis_status !== "pending" && ( // can it be repeated?
                        <div className="btn-row btn-row--start no-print">{/* the row of buttons; not printed */}
                          <button type="button" className="btn btn--primary" onClick={() => void tryAgain(r.question)}>{/* the button to repeat it */}
                            Try this question again{/* the button text */}
                          </button>{/* end of the "btn" part */}
                          {retry.error && <p className="field__error">{retry.error}</p>}{/* the error, if there is one */}
                        </div> // end of the "btn-row" part
                      )}{/* end of this optional part */}
                    </div>{/* end of the "review__body" part */}
                  </details>{/* end of the "card" part */}
                </li> // end of this li element
                ); // end of this li element
              })}{/* end of this list */}
            </ol>{/* end of the "review-list" part */}
          </section>{/* end of the "stack-md" part */}
        </> // end of the group of elements
      )}{/* end of this part */}

      <div className="btn-row btn-row--start no-print">{/* the last row; not printed */}
        <Link to="/history" className="btn btn--ghost">{/* a link to the history page */}
          Back to history{/* the link text */}
        </Link>{/* end of the "btn" part */}
      </div>{/* end of the "btn-row" part */}
    </div> // end of the "stack-xl" part
  ); // end of the returned result
} // end of SummaryPage function
