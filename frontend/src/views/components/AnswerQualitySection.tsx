import type { AnswerScoreResult, KeyPointScore } from "../../domain/types"; // load the types AnswerScoreResult, KeyPointScore from our own "types" file
import type { AnswerScoreState } from "../../viewmodels/useAnswerScore"; // load the type AnswerScoreState from our own "useAnswerScore" file
import PointEvidence from "./PointEvidence"; // load PointEvidence from our own "PointEvidence" file
import StatusMessage from "./StatusMessage"; // load StatusMessage from our own "StatusMessage" file

const LEVEL_LABEL: Record<NonNullable<AnswerScoreResult["knowledge_level"]>, string> = { // the text for each knowledge level
  limited: "Limited", // the lowest level
  basic: "Basic", // the second level
  intermediate: "Intermediate", // the third level
  advanced: "Advanced", // the highest level
}; // end of LEVEL_LABEL

const STAR_LABELS = ["Situation", "Task", "Action", "Result"]; // the four STAR parts

function count(points: KeyPointScore[]) { // count the covered points
  return `${points.filter((p) => p.covered).length} of ${points.length}`; // for example "3 of 5"
} // end of count function

function Tile({ label, value, tone }: { label: string; value: string; tone?: "good" | "warn" }) { // a small box with one result
  return ( // return what to show on screen
    <div className={`score-tile${tone ? ` score-tile--${tone}` : ""}`}>{/* its colour depends on the tone */}
      <span className="score-tile__label">{label}</span>{/* the name of the result */}
      <span className="score-tile__value">{value}</span>{/* the result itself */}
    </div> // end of this div element
  ); // end of the returned result
} // end of Tile function

function PointList({ points, labels }: { points: KeyPointScore[]; labels?: string[] }) { // a list of key points
  return ( // return what to show on screen
    <ul className="checklist">{/* the list */}
      {points.map((p, i) => { // go through the points
        const state = p.covered ? "covered" : p.conflict ? "conflict" : "missing"; // covered, contradicted or missing
        return ( // return what to show on screen
          <li key={p.text} className={`checklist__item checklist__item--${state}`}>{/* one point */}
            <span className="checklist__icon" aria-hidden="true">{/* its sign */}
              {p.covered ? "✓" : p.conflict ? "!" : ""}{/* a tick, an exclamation mark or nothing */}
            </span>{/* end of the "checklist__icon" part */}
            <span>{/* the text of the point */}
              <span className="visually-hidden">{/* text only for screen readers */}
                {p.covered ? "Covered: " : p.conflict ? "Possible conflict: " : "Not covered: "}{/* says if the point was covered */}
              </span>{/* end of the "visually-hidden" part */}
              {labels ? <strong>{labels[i]}. </strong> : null}{/* the name of the STAR part, if there is one */}
              {p.display || p.text}{/* the text of the point */}
              {p.evidence && // is there a sentence that shows it?
                (p.covered || p.conflict) && // and was the point covered or contradicted?
                (labels ? <span className="checklist__evidence">“{p.evidence}”</span> : <PointEvidence point={p} />)}{/* show the sentence, with a "Why?" button for key points */}
            </span>{/* end of this span element */}
          </li> // end of this li element
        ); // end of the returned result
      })}{/* end of this list */}
    </ul> // end of the "checklist" part
  ); // end of the returned result
} // end of PointList function

function ScoreBody({ r }: { r: AnswerScoreResult }) { // shows the whole score
  const core = r.key_points.filter((p) => p.level === "core"); // the main points
  const advanced = r.key_points.filter((p) => p.level === "advanced"); // the extra points
  const conflicts = r.key_points.filter((p) => p.conflict).length; // the number of contradicted points

  return ( // return what to show on screen
    <div className="stack-md">{/* a column with space between the parts */}
      <div className="score-tiles">{/* the row of small boxes */}
        {r.on_topic !== null && ( // was the topic checked?
          <Tile label="Relevance" value={r.on_topic ? "On topic" : "Possibly off topic"} tone={r.on_topic ? "good" : "warn"} /> // show if the answer fits the question
        )}{/* end of this optional part */}
        {r.kind === "technical" && r.knowledge_level && ( // only for technical questions
          <Tile label="Knowledge level" value={LEVEL_LABEL[r.knowledge_level]} /> // show the knowledge level
        )}{/* end of this optional part */}
        {core.length > 0 && <Tile label="Key points" value={count(core)} />}{/* show the covered main points */}
        {advanced.length > 0 && <Tile label="Deeper points" value={count(advanced)} />}{/* show the covered extra points */}
        {r.kind === "behavioural" && r.star.length > 0 && <Tile label="STAR structure" value={count(r.star)} />}{/* show the covered STAR parts */}
        {conflicts > 0 && <Tile label="To double-check" value={String(conflicts)} tone="warn" />}{/* show the contradicted points */}
      </div>{/* end of the "score-tiles" part */}

      {r.kind === "unknown" ? ( // are there no key points for this question?
        <p className="muted">There are no reference points for this question, so only relevance is shown.</p> // explain that only the topic was checked
      ) : ( // otherwise show this
        <>{/* group of elements without an extra box */}
          {r.kind === "behavioural" && r.star.length > 0 && ( // only for behavioural questions
            <div>{/* a box to group content */}
              <p className="concepts__title">Structure</p>{/* heading of the STAR part */}
              <PointList points={r.star} labels={STAR_LABELS} />{/* the four STAR points */}
            </div> // end of this div element
          )}{/* end of this optional part */}
          <div>{/* a box to group content */}
            <p className="concepts__title">Key points</p>{/* heading of the main points */}
            <PointList points={core} />{/* the main points */}
          </div>{/* end of this div element */}
          {advanced.length > 0 && ( // are there extra points?
            <details className="transcript">{/* a part that can be opened */}
              <summary>Deeper points ({count(advanced)})</summary>{/* its title */}
              <PointList points={advanced} />{/* the extra points */}
            </details> // end of the "transcript" part
          )}{/* end of this optional part */}
        </> // end of the group of elements
      )}{/* end of this part */}

      <div>{/* a box to group content */}
        <p className="concepts__title">Suggestions</p>{/* heading of the advice */}
        {r.suggestions.length ? ( // is there any advice?
          <ul className="suggestions suggestions--plain">{/* the list of advice */}
            {r.suggestions.map((s) => ( // go through the advice
              <li key={s}>{s}</li> // one advice
            ))}{/* end of this list */}
          </ul> // end of the "suggestions" part
        ) : ( // otherwise show this
          <p className="muted">No suggestions: the answer covers the reference points.</p> // text when nothing is missing
        )}{/* end of this part */}
      </div>{/* end of this div element */}
    </div> // end of the "stack-md" part
  ); // end of the returned result
} // end of ScoreBody function

interface Props { // the inputs this component accepts
  /** Live scoring on the interview screen. */
  state?: AnswerScoreState; // the score that is loading now
  onRetry?: () => void; // runs when the user tries again
  /** A stored result (report page). null = it did not run or did not complete for this answer. */
  stored?: AnswerScoreResult | null; // a saved score
  headingLevel?: 3 | 4; // the size of the headings
} // end of Props

/** Answer content compared with the question's reference key points. */
export default function AnswerQualitySection({ state, onRetry, stored, headingLevel = 3 }: Props) { // the "Answer quality" part
  const H = `h${headingLevel}` as "h3" | "h4"; // the heading tag
  const status = state ? state.status : stored ? "success" : "unavailable"; // find the state to show
  const result = state ? state.result : stored ?? null; // the live score or the saved one

  return ( // return what to show on screen
    <section className="feedback__section" aria-label="Answer quality" aria-busy={status === "loading"}>{/* the section */}
      <div className="feedback__head">{/* its top row */}
        <H className="feedback__title">Answer quality</H>{/* its heading */}
        <span className="badge badge--measured">Estimated</span>{/* a label: this is an estimate */}
      </div>{/* end of the "feedback__head" part */}

      {(status === "idle" || status === "skipped") && <p className="muted">No transcript to score.</p>}{/* text when there is nothing to score */}
      {status === "unavailable" && <p className="muted">Not available for this answer.</p>}{/* text when there is no score */}
      {status === "loading" && <StatusMessage variant="loading" compact title="Scoring your answer…" />}{/* show that it is loading */}
      {status === "error" && state && ( // did it fail?
        <StatusMessage // show a message box
          variant="error" // in the error style
          compact // the small form
          title="Answer scoring did not complete" // the title of the message
          actions={ // buttons shown with the message
            onRetry && ( // only if trying again is possible
              <button type="button" className="btn btn--secondary btn--sm" onClick={onRetry}>{/* the button */}
                Try again{/* the button text */}
              </button> // end of the "btn" part
            ) // end of this part
          } // end of actions
        >{/* end of this StatusMessage element */}
          {state.error}{/* the reason */}
        </StatusMessage> // end of this StatusMessage element
      )}{/* end of this optional part */}
      {status === "success" && result && <ScoreBody r={result} />}{/* show the score when it is ready */}

      <p className="cue-notice">{/* a note about the limits */}
        Compared with reference key points by language models. An estimate: correct points phrased differently can be
        missed.{/* end of the note */}
      </p>{/* end of the "cue-notice" part */}
    </section> // end of the "feedback__section" part
  ); // end of the returned result
} // end of AnswerQualitySection function
