import { useEffect, useRef } from "react"; // load useEffect, useRef from React, the screen-building library
import type { RecorderStatus, Recording } from "../../viewmodels/useMediaRecorder"; // load the types RecorderStatus, Recording from our own "useMediaRecorder" file
import { formatDuration } from "../../domain/scoring"; // load formatDuration from our own "scoring" file
import RecordingTimer from "./RecordingTimer"; // load RecordingTimer from our own "RecordingTimer" file
import MicLevelMeter from "./MicLevelMeter"; // load MicLevelMeter from our own "MicLevelMeter" file
import StatusMessage from "./StatusMessage"; // load StatusMessage from our own "StatusMessage" file

interface Props { // the inputs this component accepts
  status: RecorderStatus; // the state of the recorder
  elapsed: number; // seconds recorded so far
  /** Live microphone input level, 0..1. */
  level: number; // how loud it is
  maxSeconds: number; // the time limit
  recording: Recording | null; // the finished recording
  hasVideo: boolean; // is there a picture too?
  disabled?: boolean; // are the buttons switched off?
  /** Shown on the submit button and disables it, e.g. while the take is being transcribed. */
  submitBusyLabel?: string; // text while something is running
  /** Text of the submit button (default "Submit answer"). */
  submitLabel?: string; // another text for the send button
  onRecord: () => void; // runs at "Start recording"
  onStop: () => void; // runs at "Stop recording"
  onDiscard: () => void; // runs at "Record again"
  onSubmit: () => void; // runs at "Submit answer"
} // end of Props

/** Record, stop, replay (native player), re-record and submit for one answer. */
export default function RecordingControls(p: Props) { // the buttons for recording
  const isRecording = p.status === "recording"; // is it recording now?
  const stopRef = useRef<HTMLButtonElement>(null); // a link to the stop button
  const submitRef = useRef<HTMLButtonElement>(null); // a link to the send button

  // Keep keyboard focus on the next sensible control as the state changes.
  useEffect(() => { // run this code after the screen updates
    if (isRecording) stopRef.current?.focus(); // go to the stop button when recording
    else if (p.status === "recorded" && !p.submitBusyLabel) submitRef.current?.focus(); // go to the send button when done
  }, [isRecording, p.status, p.submitBusyLabel]); // end of this effect; re-created or re-run when isRecording, p.status, p.submitBusyLabel changes

  const announcement = // the text for screen readers
    p.status === "recording" ? "Recording started" : p.status === "recorded" ? "Recording stopped. Review your answer, then submit." : ""; // depends on the state

  return ( // return what to show on screen
    <section className="card controls" aria-label="Answer recording">{/* the box */}
      <p className="visually-hidden" aria-live="assertive">{/* hidden text, read aloud at once */}
        {announcement}{/* the text */}
      </p>{/* end of the "visually-hidden" part */}
      <div className="controls__top">{/* the top row */}
        <RecordingTimer elapsed={p.recording ? p.recording.durationS : p.elapsed} max={p.maxSeconds} recording={isRecording} />{/* the clock */}
        {isRecording && ( // only while recording
          <span className="pill pill--rec">{/* the "Recording" sign */}
            <span className="rec-dot" aria-hidden="true" /> Recording{/* a red dot and the text */}
          </span> // end of the "pill" part
        )}{/* end of this optional part */}
        {(isRecording || p.status === "live") && ( // is the microphone open?
          <span className="controls__meter" title="Microphone input level">{/* the place for the loudness */}
            <span className="visually-hidden">Microphone input level</span>{/* its name for screen readers */}
            <MicLevelMeter level={p.level} active />{/* the loudness bars */}
          </span> // end of the "controls__meter" part
        )}{/* end of this part */}
      </div>{/* end of the "controls__top" part */}

      {p.recording?.silent && ( // was there no sound?
        <StatusMessage variant="warning" title="No sound was picked up">{/* show a warning */}
          Check that the microphone is not muted and that the browser can use it (site settings, and on Windows
          Settings › Privacy &amp; security › Microphone), then reload and record again. An answer without speech is not scored.{/* how to fix it */}
        </StatusMessage> // end of this StatusMessage element
      )}{/* end of this optional part */}

      {p.recording ? ( // is there a finished recording?
        <div className="replay">{/* the part for listening again */}
          <p className="replay__label">{/* its name */}
            Your answer · {formatDuration(p.recording.durationS)}{/* with the length */}
          </p>{/* end of the "replay__label" part */}
          {p.hasVideo ? ( // with picture or only sound?
            <video className="replay__media" src={p.recording.url} controls playsInline aria-label="Replay of your recorded answer" /> // the video player
          ) : ( // otherwise show this
            <audio className="replay__media" src={p.recording.url} controls aria-label="Replay of your recorded answer" /> // the sound player
          )}{/* end of this part */}
          <div className="btn-row">{/* the row of buttons */}
            <button type="button" className={p.recording.silent ? "btn btn--primary" : "btn btn--secondary"} onClick={p.onDiscard} disabled={p.disabled}>{/* delete and record again */}
              Record again{/* the button text */}
            </button>{/* end of this button element */}
            <button // a button
              ref={submitRef} // the link from above
              type="button" // a normal button that does not submit a form
              className={p.recording.silent ? "btn btn--ghost" : "btn btn--primary"} // its look depends on the sound
              onClick={p.onSubmit} // send the answer
              disabled={p.disabled || !!p.submitBusyLabel} // off while something is running
            >{/* end of this button element */}
              {p.submitBusyLabel ?? (p.recording.silent ? "Submit anyway" : (p.submitLabel ?? "Submit answer"))}{/* the button text */}
            </button>{/* end of this button element */}
          </div>{/* end of the "btn-row" part */}
        </div> // end of the "replay" part
      ) : ( // otherwise show this
        <div className="btn-row">{/* the row of buttons */}
          {isRecording ? ( // is it recording now?
            <button ref={stopRef} type="button" className="btn btn--danger btn--lg" onClick={p.onStop}>{/* the stop button */}
              <span className="stop-icon" aria-hidden="true" /> Stop recording{/* a square and the text */}
            </button> // end of the "btn" part
          ) : ( // otherwise show this
            <button // a button
              type="button" // a normal button that does not submit a form
              className="btn btn--primary btn--lg" // the look of the start button
              onClick={p.onRecord} // start recording
              disabled={p.disabled || p.status === "opening"} // off while the microphone is being opened
            >{/* end of this button element */}
              <span className="rec-dot rec-dot--light" aria-hidden="true" />{/* a light dot */}
              {p.status === "opening" ? "Opening microphone…" : "Start recording"}{/* the button text */}
            </button> // end of this button element
          )}{/* end of this part */}
        </div> // end of the "btn-row" part
      )}{/* end of this part */}
    </section> // end of the "card" part
  ); // end of the returned result
} // end of RecordingControls function
