import type { TextEmotionResult } from "../../domain/types"; // load the type TextEmotionResult from our own "types" file
import { // load the names listed below
  NO_SIGNAL_TEXT, // the no signal text part
  NO_SUGGESTION_TEXT, // the no suggestion text part
  selectDisplayedEmotions, // the select displayed emotions part
  suggestionsFor, // the suggestions for part
  thresholdFor, // the threshold for part
} from "../../domain/emotionFeedback"; // end of the list, all loaded from our own "emotionFeedback" file
import type { TextEmotionState } from "../../viewmodels/useTextEmotion"; // load the type TextEmotionState from our own "useTextEmotion" file
import StatusMessage from "./StatusMessage"; // load StatusMessage from our own "StatusMessage" file

const STANDING_NOTICE = // the note that is always shown
  "Experimental. Detects emotional wording; trained on Reddit comments. " + // its first part
  "Not a measure of knowledge, correctness, confidence, anxiety, passion or job suitability."; // its second part

function labelName(label: string): string { // write an emotion with a capital letter
  return label.charAt(0).toUpperCase() + label.slice(1); // first letter large, rest the same
} // end of labelName function

function formatProbability(p: number): string { // write a chance as percent
  if (p > 0 && p < 0.01) return "<1%"; // very small values
  return `${Math.round(p * 100)}%`; // a whole number
} // end of formatProbability function

function TechnicalDetails({ result, transcript }: { result: TextEmotionResult; transcript?: string }) { // the part with all details
  const rows = Object.entries(result.scores).sort((a, b) => b[1] - a[1]); // all emotions, strongest first
  const detected = new Set(result.detected_labels); // the emotions that were found
  return ( // return what to show on screen
    <details className="transcript">{/* a part that can be opened */}
      <summary>Technical details</summary>{/* its title */}
      <div className="stack-sm">{/* a column with small space */}
        <p className="muted small">All {rows.length} labels, with each label's detection threshold in brackets.</p>{/* a short explanation */}
        <ul className="emotion-scores" aria-label="All label scores">{/* the list of all emotions */}
          {rows.map(([name, p]) => ( // go through them
            <li key={name} className={`emotion-score${detected.has(name) ? " is-detected" : ""}`}>{/* one emotion */}
              <span className="emotion-score__label">{/* its name */}
                {labelName(name)}{/* the text */}
                {detected.has(name) && <span className="visually-hidden"> (detected)</span>}{/* more text for screen readers */}
              </span>{/* end of the "emotion-score__label" part */}
              <span className="score__track" aria-hidden="true">{/* the bar */}
                <span className="score__fill score__fill--emotion" style={{ width: `${Math.round(p * 100)}%` }} />{/* its width shows the chance */}
              </span>{/* end of the "score__track" part */}
              <span className="emotion-score__value">{/* the numbers */}
                {formatProbability(p)} <span className="muted">({formatProbability(thresholdFor(result, name))})</span>{/* the chance and the cut-off */}
              </span>{/* end of the "emotion-score__value" part */}
            </li> // end of this li element
          ))}{/* end of this list */}
        </ul>{/* end of the "emotion-scores" part */}
        <p className="muted small">{/* the line about the model */}
          Model: {result.model}.{result.chunks > 1 && ` This long answer was analysed in ${result.chunks} overlapping parts.`}{/* its name and the number of parts */}
        </p>{/* end of the "muted" part */}
        {transcript && ( // is the text known?
          <>{/* group of elements without an extra box */}
            <p className="concepts__title">Analysed transcript</p>{/* heading */}
            <p className="small">{transcript}</p>{/* the text that was checked */}
          </> // end of the group of elements
        )}{/* end of this optional part */}
      </div>{/* end of the "stack-sm" part */}
    </details> // end of the "transcript" part
  ); // end of the returned result
} // end of TechnicalDetails function

/** The concise result: up to three allowlisted labels and the suggestions tied to them. */
export function EmotionSummary({ result, transcript }: { result: TextEmotionResult; transcript?: string }) { // the short result
  const shown = selectDisplayedEmotions(result); // at most three emotions
  const suggestions = suggestionsFor(shown); // the advice for them
  return ( // return what to show on screen
    <div className="emotion">{/* the frame */}
      <div>{/* a box to group content */}
        <p className="concepts__title">Detected</p>{/* heading of the emotions */}
        {shown.length ? ( // was any found?
          <ul className="chips">{/* the list */}
            {shown.map((e) => ( // go through them
              <li key={e.label} className="chip chip--emotion">{/* one emotion */}
                {e.display} <span className="chip__score">{formatProbability(e.score)}</span>{/* its name and chance */}
              </li> // end of the "chip" part
            ))}{/* end of this list */}
          </ul> // end of the "chips" part
        ) : ( // otherwise show this
          <p className="muted">{NO_SIGNAL_TEXT}</p> // text when none was found
        )}{/* end of this part */}
      </div>{/* end of this div element */}
      <div>{/* a box to group content */}
        <p className="concepts__title">Suggestions</p>{/* heading of the advice */}
        {suggestions.length ? ( // is there any advice?
          <ul className="suggestions suggestions--plain">{/* the list */}
            {suggestions.map((s) => ( // go through the advice
              <li key={s}>{s}</li> // one advice
            ))}{/* end of this list */}
          </ul> // end of the "suggestions" part
        ) : ( // otherwise show this
          <p className="muted">{NO_SUGGESTION_TEXT}</p> // text when there is none
        )}{/* end of this part */}
      </div>{/* end of this div element */}
      <TechnicalDetails result={result} transcript={transcript} />{/* the details below */}
    </div> // end of the "emotion" part
  ); // end of the returned result
} // end of EmotionSummary function

interface Props { // the inputs this component accepts
  /** Live analysis on the interview screen. */
  state?: TextEmotionState; // the result that is loading now
  onRetry?: () => void; // runs when the user tries again
  /** A stored result (report page). null = it did not run or did not complete for this answer. */
  stored?: TextEmotionResult | null; // a saved result
  headingLevel?: 3 | 4; // the size of the headings
} // end of Props

/** Experimental text emotion analysis, kept apart from the other feedback. */
export default function TextEmotionSection({ state, onRetry, stored, headingLevel = 3 }: Props) { // the "Text emotion analysis" part
  const H = `h${headingLevel}` as "h3" | "h4"; // the heading tag
  const status = state ? state.status : stored ? "success" : "unavailable"; // find the state to show
  const result = state ? state.result : stored ?? null; // the live result or the saved one

  return ( // return what to show on screen
    <section className="feedback__section" aria-label="Experimental text emotion analysis" aria-busy={status === "loading"}>{/* the section */}
      <div className="feedback__head">{/* its top row */}
        <H className="feedback__title">Text emotion analysis</H>{/* its heading */}
        <span className="badge badge--experimental">Experimental</span>{/* a label: this is experimental */}
      </div>{/* end of the "feedback__head" part */}

      {(status === "idle" || status === "skipped") && ( // is there no text?
        <p className="muted">No transcript to analyse.</p> // say so
      )}{/* end of this part */}

      {status === "unavailable" && <p className="muted">Not available for this answer.</p>}{/* text when there is no result */}

      {status === "loading" && ( // is it loading?
        <StatusMessage variant="loading" compact title="Analysing…" /> // show that
      )}{/* end of this optional part */}

      {status === "error" && state && ( // did it fail?
        <StatusMessage // show a message box
          variant="error" // in the error style
          compact // the small form
          title="Text emotion analysis did not complete" // the title of the message
          actions={ // buttons shown with the message
            onRetry && ( // only if trying again is possible
              <button type="button" className="btn btn--secondary btn--sm" onClick={onRetry}>{/* the button */}
                Try again{/* the button text */}
              </button> // end of the "btn" part
            ) // end of this part
          } // end of actions
        >{/* end of this StatusMessage element */}
          {state.error && /[.!?]$/.test(state.error) ? state.error : `${state.error}.`}{/* the reason, with a full stop at the end */}
        </StatusMessage> // end of this StatusMessage element
      )}{/* end of this optional part */}

      {status === "success" && result && <EmotionSummary result={result} transcript={state?.transcript} />}{/* show the result when it is ready */}

      <p className="cue-notice">{STANDING_NOTICE}</p>{/* the note about the limits */}
    </section> // end of the "feedback__section" part
  ); // end of the returned result
} // end of TextEmotionSection function
