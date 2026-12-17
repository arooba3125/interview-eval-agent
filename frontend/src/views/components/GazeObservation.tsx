import type { GazeDirection } from "../../domain/types"; // load the type GazeDirection from our own "types" file
import type { GazeState, GazeTally } from "../../viewmodels/useGazeObservation"; // load the types GazeState, GazeTally from our own "useGazeObservation" file
import StatusMessage from "./StatusMessage"; // load StatusMessage from our own "StatusMessage" file

const LABELS: Record<GazeDirection | "no_face", string> = { // the text for each direction
  toward_screen: "Toward the screen or camera", // looking at the screen
  left: "To your left", // looking left
  right: "To your right", // looking right
  up: "Upward", // looking up
  down: "Downward", // looking down
  no_face: "No face found", // no face in the picture
}; // end of LABELS

const ORDER: (GazeDirection | "no_face")[] = ["toward_screen", "left", "right", "up", "down", "no_face"]; // the order in the list

export const GAZE_NOTICE = "Approximate visual observation, not a psychological or candidate assessment."; // a note about the limits

function Tally({ tally, samples }: { tally: GazeTally; samples: number }) { // the counter list
  const rows = ORDER.filter((k) => tally[k] > 0); // only directions that were seen
  return ( // return what to show on screen
    <div>{/* a box to group content */}
      <p className="concepts__title">This answer ({samples} {samples === 1 ? "reading" : "readings"})</p>{/* the heading with the number of checks */}
      <ul className="gaze-tally">{/* the list */}
        {rows.map((k) => ( // go through the directions
          <li key={k}>{/* one row */}
            <span>{LABELS[k]}</span>{/* the direction */}
            <span className="gaze-tally__count">{tally[k]}</span>{/* how often it was seen */}
          </li> // end of this li element
        ))}{/* end of this list */}
      </ul>{/* end of the "gaze-tally" part */}
    </div> // end of this div element
  ); // end of the returned result
} // end of Tally function

interface Props { // the inputs this component accepts
  state: GazeState; // the state and results
  onRetry: () => void; // runs when the user tries again
  /** Error text from the camera/microphone, if opening them failed. */
  cameraError?: string | null; // the camera problem, if there is one
} // end of Props

/**
 * Live, approximate gaze direction while recording. Shown beside the camera, apart from the
 * answer feedback, transcription and text emotion results. Nothing here is stored.
 */
export default function GazeObservation({ state, onRetry, cameraError }: Props) { // the box for the eye direction
  const { status, latest } = state; // the state and the last result
  if (status === "off") return null; // show nothing when the camera is off

  return ( // return what to show on screen
    <section className="card gaze stack-sm" aria-labelledby="gaze-title" aria-busy={status === "loading"}>{/* the box */}
      <div className="feedback__head">{/* its top row */}
        <h2 id="gaze-title" className="h3">{/* its heading */}
          Gaze direction{/* the heading text */}
        </h2>{/* end of the "h3" part */}
        <span className="badge badge--experimental">Approximate</span>{/* a label: this is not exact */}
      </div>{/* end of the "feedback__head" part */}

      {status === "no-consent" && ( // did the user not agree?
        <p className="muted small">{/* a short note */}
          Off for this interview.{/* the text */}
        </p> // end of the "muted" part
      )}{/* end of this optional part */}

      {status === "unavailable" && ( // is there no camera picture?
        <StatusMessage variant="warning" compact title="Camera not available">{/* show a warning */}
          {cameraError ?? "No camera picture is available, so gaze cannot be estimated."}{/* the reason */}
        </StatusMessage> // end of this StatusMessage element
      )}{/* end of this optional part */}

      {status === "waiting" && ( // is it waiting for a recording?
        <p className="muted small">{/* a short note */}
          Starts when you record.{/* the text */}
        </p> // end of the "muted" part
      )}{/* end of this optional part */}

      {status === "loading" && !latest && ( // is the first result coming?
        <StatusMessage variant="loading" compact title="Estimating gaze…" /> // show that it is loading
      )}{/* end of this optional part */}

      {status === "error" && ( // did it fail?
        <StatusMessage // show a message box
          variant="error" // in the error style
          compact // the small form
          title="Gaze estimation stopped" // the title of the message
          actions={ // buttons shown with the message
            <button type="button" className="btn btn--secondary btn--sm" onClick={onRetry}>{/* the button */}
              Try again{/* the button text */}
            </button> // end of the "btn" part
          } // end of actions
        >{/* end of this StatusMessage element */}
          {state.error && /[.!?]$/.test(state.error) ? state.error : `${state.error}.`}{/* the reason, with a full stop at the end */}
        </StatusMessage> // end of this StatusMessage element
      )}{/* end of this optional part */}

      {latest && ( // is there a result?
        <div className="stack-sm" aria-live="polite">{/* read new results aloud in screen readers */}
          <p className="gaze__now">{/* the row with the last result */}
            <span className="muted small">Latest estimate</span>{/* its name */}
            <strong>{LABELS[latest.direction ?? "no_face"]}</strong>{/* the direction */}
            {latest.direction && ( // was a face found?
              <span className="muted small">Confidence {Math.round(latest.confidence * 100)}%</span> // how well the pictures agree
            )}{/* end of this optional part */}
          </p>{/* end of the "gaze__now" part */}
          <Tally tally={state.tally} samples={state.samples} />{/* the counters of this answer */}
        </div> // end of the "stack-sm" part
      )}{/* end of this optional part */}

      {status !== "no-consent" && <p className="cue-notice">{GAZE_NOTICE}</p>}{/* the note about the limits */}
    </section> // end of the "card" part
  ); // end of the returned result
} // end of GazeObservation function
