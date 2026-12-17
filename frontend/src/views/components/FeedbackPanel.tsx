import type { AnswerScoreResult, DeliveryMeasurements, DeliveryMetric, TextEmotionResult } from "../../domain/types"; // load the types AnswerScoreResult, DeliveryMeasurements, DeliveryMetric, TextEmotionResult from our own "types" file
import AnswerQualitySection from "./AnswerQualitySection"; // load AnswerQualitySection from our own "AnswerQualitySection" file
import type { AnswerScoreState } from "../../viewmodels/useAnswerScore"; // load the type AnswerScoreState from our own "useAnswerScore" file
import PitchContour from "./PitchContour"; // load PitchContour from our own "PitchContour" file
import TextEmotionSection from "./TextEmotionSection"; // load TextEmotionSection from our own "TextEmotionSection" file
import type { TextEmotionState } from "../../viewmodels/useTextEmotion"; // load the type TextEmotionState from our own "useTextEmotion" file

// Per-answer feedback. Every value shown comes from a live model or measurement of the actual
// recording; features that are not implemented say so instead of showing invented values.

const MEASURED_SIGNALS: DeliveryMetric["signal"][] = ["speaking_pace", "long_pauses", "filler_words", "volume", "pitch"]; // the five measured things, in order

const MEASURED_LABEL: Record<DeliveryMetric["signal"], string> = { // the name of each one
  speaking_pace: "Speaking pace", // how fast the user spoke
  long_pauses: "Long pauses", // how many long pauses
  filler_words: "Filler words", // how many "um" and "uh"
  volume: "Relative volume", // how the loudness changed
  pitch: "Pitch variation", // how the voice went up and down
}; // end of MEASURED_LABEL

const NOT_MEASURED = "Could not calculate: the recording could not be transcribed."; // text when there is no transcript
const SAVED_EARLIER = "Could not calculate: this answer was saved before the app measured this."; // text for old answers

function measuredValue(m: DeliveryMetric): string { // turn a measurement into text
  if (m.status !== "measured" || m.value === null) return "Could not calculate"; // it was not measured
  switch (m.signal) { // choose by kind
    case "speaking_pace": // speaking speed
      return `${m.value} words/min`; // words per minute
    case "long_pauses": // long pauses
      return m.value === 1 ? "1 pause of 3 s or more" : `${m.value} pauses of 3 s or more`; // "pause" or "pauses"
    case "filler_words": // filler words
      return m.value === 1 ? "1 filler word" : `${m.value} filler words`; // "word" or "words"
    case "pitch": // voice movement
      return `${String(m.value).charAt(0).toUpperCase()}${String(m.value).slice(1)} (${m.details.range_st} semitones)`; // the word with a capital letter and the number
    default: // everything else
      return `${String(m.value).charAt(0).toUpperCase()}${String(m.value).slice(1)}`; // the word with a capital letter
  } // end of this part
} // end of measuredValue function

interface FillerEventDetail { // one filler word that was heard
  kind: string; // "uh" or "um"
  start_s: number; // when it was heard
} // end of FillerEventDetail

function clock(s: number): string { // turn seconds into text like 1:05
  const t = Math.floor(s); // a whole number
  return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`; // minutes, then seconds with two digits
} // end of clock function

/** Where the detected "uh" / "um" sounds are (filler model only). */
function fillerTimes(m: DeliveryMetric): string | null { // list when fillers were heard
  const events = (m.details as { events?: FillerEventDetail[] } | undefined)?.events; // the list of fillers, if there is one
  if (m.signal !== "filler_words" || m.status !== "measured" || !events?.length) return null; // nothing to show
  const shown = events.slice(0, 8).map((e) => `${clock(e.start_s)} (${e.kind})`); // the first eight with time and kind
  return `Heard at ${shown.join(", ")}${events.length > 8 ? ` and ${events.length - 8} more` : ""}.`; // join them into a sentence
} // end of fillerTimes function

/** The pitch curve of the answer, when pitch was measured. */
function pitchContour(m: DeliveryMetric) { // draw the voice curve
  const c = (m.details as { contour?: { start_s: number; end_s: number; semitones: (number | null)[] } } | undefined)?.contour; // the curve, if there is one
  if (m.signal !== "pitch" || m.status !== "measured" || !c) return null; // nothing to show
  return <PitchContour values={c.semitones} startS={c.start_s} endS={c.end_s} />; // the drawing
} // end of pitchContour function

/** Delivery measured from the candidate's actual recording; "could not calculate" when unreliable. */
function MeasuredDeliverySection({ report, H }: { report: DeliveryMeasurements | null; H: "h3" | "h4" }) { // the part with all measurements
  const metrics = MEASURED_SIGNALS.map( // get each measurement
    (signal) => // one after the other
      report?.metrics.find((m) => m.signal === signal) ?? // find it in the results
      ({ signal, status: "not_available", value: null, unit: "", note: report ? SAVED_EARLIER : NOT_MEASURED, details: {} } as DeliveryMetric), // or say that it is missing
  ); // end of metrics
  return ( // return what to show on screen
    <section className="feedback__section" aria-label="Delivery observations">{/* the section */}
      <div className="feedback__head">{/* its top row */}
        <H className="feedback__title">Delivery observations</H>{/* its heading */}
        <span className="badge badge--measured">Measured</span>{/* a label: this was measured */}
      </div>{/* end of the "feedback__head" part */}
      <dl className="observations">{/* the list of measurements */}
        {metrics.map((m) => ( // go through them
          <div key={m.signal} className={`observation${m.status === "measured" ? "" : " observation--na"}`}>{/* one measurement */}
            <dt>{MEASURED_LABEL[m.signal]}</dt>{/* its name */}
            <dd>{/* its result */}
              <span className="observation__value">{measuredValue(m)}</span>{/* the value */}
              <span className="observation__note">{/* the explanation */}
                {m.status === "measured" ? m.note : m.note.replace(/^Could not calculate:\s*/i, "Reason: ")}{/* the note, or the reason why it is missing */}
              </span>{/* end of the "observation__note" part */}
              {fillerTimes(m) && <span className="observation__note">{fillerTimes(m)}</span>}{/* the times of the filler words */}
              {pitchContour(m)}{/* the voice curve */}
            </dd>{/* end of this dd element */}
          </div> // end of this div element
        ))}{/* end of this list */}
      </dl>{/* end of the "observations" part */}
      <details className="transcript">{/* a part that can be opened */}
        <summary>How these are measured</summary>{/* its title */}
        <ul className="small">{/* the list of explanations */}
          <li>{/* one list item */}
            <strong>Speaking pace:</strong> words per minute, excluding filler words. 120–160 is a common
            comfortable range.{/* end of the explanation of speed */}
          </li>{/* end of this li element */}
          <li>{/* one list item */}
            <strong>Long pauses:</strong> gaps of 3 seconds or more between words.{/* explains long pauses */}
          </li>{/* end of this li element */}
          <li>{/* one list item */}
            <strong>Filler words:</strong> “uh” and “um” detected from the audio by a speech model (from the
            transcript if the model is not installed), plus “you know” and “I mean” from the transcript.{/* end of the explanation of fillers */}
          </li>{/* end of this li element */}
          <li>{/* one list item */}
            <strong>Relative volume:</strong> the last third of the answer compared with the first; a change of 6 dB
            or more is reported.{/* end of the explanation of loudness */}
          </li>{/* end of this li element */}
          <li>{/* one list item */}
            <strong>Pitch variation:</strong> how far your pitch moves around your own middle pitch, so high and low
            voices compare fairly. 3.5 to 7 semitones is typical when people speak freely; under 3 is called narrow. Rising
            phrase endings are counted, not judged: they are normal in questions, lists and many accents.{/* end of the explanation of voice movement */}
          </li>{/* end of this li element */}
          <li>Not calculated when the answer is too short or the transcript is uncertain.</li>{/* when nothing can be measured */}
        </ul>{/* end of the "small" part */}
      </details>{/* end of the "transcript" part */}
    </section> // end of the "feedback__section" part
  ); // end of the returned result
} // end of MeasuredDeliverySection function

interface Props { // the inputs this component accepts
  /** Heading level of the panel's own section headings. */
  headingLevel?: 3 | 4; // the size of the headings
  /**
   * Delivery measured from the actual recording. null: could not be measured;
   * undefined: not measured for this answer (saved by an older version).
   */
  measuredDelivery?: DeliveryMeasurements | null; // the measurements
  /** The reviewed transcript (interview screen only; the text is not stored). */
  transcript?: string; // the spoken text
  /** Live text emotion analysis (interview screen). */
  textEmotion?: { state: TextEmotionState; onRetry: () => void }; // emotions that are loading now
  /** Stored text emotion result (report page). */
  storedTextEmotion?: TextEmotionResult | null; // saved emotions
  /** Live answer scoring (interview screen). */
  answerScore?: { state: AnswerScoreState; onRetry: () => void }; // a score that is loading now
  /** Stored answer score (report page). */
  storedAnswerScore?: AnswerScoreResult | null; // a saved score
} // end of Props

/**
 * Feedback for one answer: transcript, answer quality, measured delivery
 * and the experimental text emotion analysis with suggestions from its detected labels.
 */
export default function FeedbackPanel({ // all feedback for one answer
  headingLevel = 3, // size of the headings, 3 if not given
  measuredDelivery, // the measurements
  transcript, // the spoken text
  textEmotion, // the live emotions
  storedTextEmotion, // the saved emotions
  answerScore, // the live score
  storedAnswerScore, // the saved score
}: Props) { // end of the inputs of FeedbackPanel function; the body starts
  const H = `h${headingLevel}` as "h3" | "h4"; // the heading tag

  return ( // return what to show on screen
    <div className="feedback">{/* the frame around all parts */}
      {transcript !== undefined && ( // is there a spoken text?
        <section className="feedback__section" aria-label="Transcript">{/* the section for it */}
          <details className="transcript">{/* a part that can be opened */}
            <summary>Transcript</summary>{/* its title */}
            {transcript ? <p>{transcript}</p> : <p className="muted">No transcript was submitted for this answer.</p>}{/* the text, or a note that there is none */}
          </details>{/* end of the "transcript" part */}
        </section> // end of the "feedback__section" part
      )}{/* end of this optional part */}

      {answerScore ? ( // is there a live score?
        <AnswerQualitySection state={answerScore.state} onRetry={answerScore.onRetry} headingLevel={headingLevel} /> // show the live score
      ) : ( // otherwise show this
        <AnswerQualitySection stored={storedAnswerScore ?? null} headingLevel={headingLevel} /> // otherwise the saved one
      )}{/* end of this part */}

      {measuredDelivery === undefined ? ( // was nothing measured?
        <section className="feedback__section" aria-label="Delivery observations">{/* the section for measurements */}
          <div className="feedback__head">{/* its top row */}
            <H className="feedback__title">Delivery observations</H>{/* its heading */}
            <span className="badge badge--unavailable">Not available</span>{/* a label: not available */}
          </div>{/* end of the "feedback__head" part */}
          <p className="muted">Not measured for this answer.</p>{/* a short note */}
        </section> // end of the "feedback__section" part
      ) : ( // otherwise show this
        <MeasuredDeliverySection report={measuredDelivery} H={H} /> // show the measurements
      )}{/* end of this part */}

      {textEmotion ? ( // are there live emotions?
        <TextEmotionSection state={textEmotion.state} onRetry={textEmotion.onRetry} headingLevel={headingLevel} /> // show the live emotions
      ) : ( // otherwise show this
        <TextEmotionSection stored={storedTextEmotion ?? null} headingLevel={headingLevel} /> // otherwise the saved ones
      )}{/* end of this part */}
    </div> // end of the "feedback" part
  ); // end of the returned result
} // end of FeedbackPanel function
