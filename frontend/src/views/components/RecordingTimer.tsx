import { formatDuration } from "../../domain/scoring"; // load formatDuration from our own "scoring" file

export default function RecordingTimer({ elapsed, max, recording }: { elapsed: number; max: number; recording: boolean }) { // the clock for the recording
  const nearLimit = recording && max - elapsed <= 15; // are only 15 seconds left?
  return ( // return what to show on screen
    <div className={`timer${recording ? " timer--live" : ""}${nearLimit ? " timer--warn" : ""}`}>{/* its colour depends on that */}
      <span className="timer__time" aria-hidden="true">{/* the time so far */}
        {formatDuration(elapsed)}{/* as text */}
      </span>{/* end of the "timer__time" part */}
      <span className="timer__max" aria-hidden="true">{/* the time limit */}
        / {formatDuration(max)}{/* as text */}
      </span>{/* end of the "timer__max" part */}
      <span className="visually-hidden">{/* the same for screen readers */}
        {formatDuration(elapsed)} recorded of {formatDuration(max)} maximum{/* in words */}
      </span>{/* end of the "visually-hidden" part */}
      {nearLimit && <span className="timer__note">Recording stops at {formatDuration(max)}</span>}{/* a warning near the end */}
    </div> // end of this div element
  ); // end of the returned result
} // end of RecordingTimer function
