import type { GazeDirection } from "../../domain/types";
import type { GazeState, GazeTally } from "../../viewmodels/useGazeObservation";
import StatusMessage from "./StatusMessage";

const LABELS: Record<GazeDirection | "no_face", string> = {
  toward_screen: "Toward the screen or camera",
  left: "To your left",
  right: "To your right",
  up: "Upward",
  down: "Downward",
  no_face: "No face found",
};

const ORDER: (GazeDirection | "no_face")[] = ["toward_screen", "left", "right", "up", "down", "no_face"];

export const GAZE_NOTICE = "Approximate visual observation, not a psychological or candidate assessment.";

function Tally({ tally, samples }: { tally: GazeTally; samples: number }) {
  const rows = ORDER.filter((k) => tally[k] > 0);
  return (
    <div>
      <p className="concepts__title">This answer ({samples} {samples === 1 ? "reading" : "readings"})</p>
      <ul className="gaze-tally">
        {rows.map((k) => (
          <li key={k}>
            <span>{LABELS[k]}</span>
            <span className="gaze-tally__count">{tally[k]}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

interface Props {
  state: GazeState;
  onRetry: () => void;
  /** Error text from the camera/microphone, if opening them failed. */
  cameraError?: string | null;
}

/**
 * Live, approximate gaze direction while recording. Shown beside the camera, apart from the
 * answer feedback, transcription and text emotion results. Nothing here is stored.
 */
export default function GazeObservation({ state, onRetry, cameraError }: Props) {
  const { status, latest } = state;
  if (status === "off") return null;

  return (
    <section className="card gaze stack-sm" aria-labelledby="gaze-title" aria-busy={status === "loading"}>
      <div className="feedback__head">
        <h2 id="gaze-title" className="h3">
          Gaze direction
        </h2>
        <span className="badge badge--experimental">Approximate</span>
      </div>

      {status === "no-consent" && (
        <p className="muted small">
          Off for this interview.
        </p>
      )}

      {status === "unavailable" && (
        <StatusMessage variant="warning" compact title="Camera not available">
          {cameraError ?? "No camera picture is available, so gaze cannot be estimated."}
        </StatusMessage>
      )}

      {status === "waiting" && (
        <p className="muted small">
          Starts when you record.
        </p>
      )}

      {status === "loading" && !latest && (
        <StatusMessage variant="loading" compact title="Estimating gaze…" />
      )}

      {status === "error" && (
        <StatusMessage
          variant="error"
          compact
          title="Gaze estimation stopped"
          actions={
            <button type="button" className="btn btn--secondary btn--sm" onClick={onRetry}>
              Try again
            </button>
          }
        >
          {state.error && /[.!?]$/.test(state.error) ? state.error : `${state.error}.`}
        </StatusMessage>
      )}

      {latest && (
        <div className="stack-sm" aria-live="polite">
          <p className="gaze__now">
            <span className="muted small">Latest estimate</span>
            <strong>{LABELS[latest.direction ?? "no_face"]}</strong>
            {latest.direction && (
              <span className="muted small">Confidence {Math.round(latest.confidence * 100)}%</span>
            )}
          </p>
          <Tally tally={state.tally} samples={state.samples} />
        </div>
      )}

      {status !== "no-consent" && <p className="cue-notice">{GAZE_NOTICE}</p>}
    </section>
  );
}
