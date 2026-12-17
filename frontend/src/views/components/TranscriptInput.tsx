import { MAX_TRANSCRIPT_CHARS } from "../../services/textEmotionApi"; // load MAX_TRANSCRIPT_CHARS from our own "textEmotionApi" file
import type { TranscriptionState } from "../../viewmodels/useTranscription"; // load the type TranscriptionState from our own "useTranscription" file
import StatusMessage from "./StatusMessage"; // load StatusMessage from our own "StatusMessage" file

interface Props { // the inputs this component accepts
  value: string; // the text in the box
  onChange: (value: string) => void; // runs when the user types
  /** Speech-to-text of the current take. */
  transcription: TranscriptionState; // the state of speech to text
  /** True once a take has been recorded. */
  hasRecording: boolean; // is there a recording?
  onRetry: () => void; // runs when the user tries again
  disabled?: boolean; // is the box switched off?
} // end of Props

function hint(p: Props): string { // choose the help text
  if (!p.hasRecording) { // is there no recording yet?
    return "Your answer is transcribed here when you stop recording. You can also type it."; // explain what will happen
  } // end of this if check
  switch (p.transcription.status) { // choose by state
    case "loading": // it is running
      return "Transcribing your recording…"; // say so
    case "success": // it worked
      return p.transcription.result?.speech_detected // were words found?
        ? "Check the transcript and correct any mistakes before submitting." // ask the user to check them
        : "No speech detected. Type what you said, or record again."; // ask the user to type
    case "error": // it failed
      return "Transcription failed. Type what you said, or try again."; // ask the user to type
    default: // anything else
      return "Type or correct what you said."; // the general text
  } // end of this part
} // end of hint function

/**
 * Transcript of the current take: filled in by local speech-to-text, then reviewed and edited by
 * the candidate. Used only for the experimental text emotion analysis when they submit.
 */
export default function TranscriptInput(p: Props) { // the box with the spoken text
  const { transcription: t } = p; // the state, with a short name
  const busy = t.status === "loading"; // is it running?
  return ( // return what to show on screen
    <section className="card transcript-input" aria-labelledby="answer-transcript-label" aria-busy={busy}>{/* the box */}
      <label id="answer-transcript-label" className="field__label" htmlFor="answer-transcript">{/* its name */}
        Transcript{/* the text of the name */}
      </label>{/* end of the "field__label" part */}
      <p className="field__hint" id="answer-transcript-hint" aria-live="polite">{/* the help text, also read by screen readers */}
        {hint(p)}{/* chosen by the function above */}
      </p>{/* end of the "field__hint" part */}

      {busy && <StatusMessage variant="loading" compact title="Transcribing…" />}{/* show that it is running */}

      {t.status === "error" && ( // did it fail?
        <StatusMessage // show a message box
          variant="error" // in the error style
          compact // the small form
          title="The recording could not be transcribed" // the title of the message
          actions={ // buttons shown with the message
            <button type="button" className="btn btn--secondary btn--sm" onClick={p.onRetry}>{/* the button */}
              Try again{/* the button text */}
            </button> // end of the "btn" part
          } // end of actions
        >{/* end of this StatusMessage element */}
          {t.error && /[.!?]$/.test(t.error) ? t.error : `${t.error}.`}{/* the reason, with a full stop at the end */}
        </StatusMessage> // end of this StatusMessage element
      )}{/* end of this optional part */}

      {t.status === "success" && t.result && !t.result.speech_detected && ( // did it work, but without words?
        <StatusMessage variant="warning" compact title="No speech detected">{/* show a warning */}
          The model heard no words in this {Math.round(t.result.duration_s)}-second recording.{/* with the length of the recording */}
        </StatusMessage> // end of this StatusMessage element
      )}{/* end of this optional part */}

      <textarea // the field for the text
        id="answer-transcript" // its id
        className="input input--textarea" // its look
        rows={5} // five lines high
        maxLength={MAX_TRANSCRIPT_CHARS} // the longest text allowed
        value={p.value} // the text now
        onChange={(e) => p.onChange(e.target.value)} // tell the page what was typed
        disabled={p.disabled || busy} // off while speech to text is running
        placeholder={busy ? "Transcribing…" : undefined} // the text while waiting
        aria-describedby="answer-transcript-hint answer-transcript-count" // its help texts
      />{/* end of this textarea element */}
      <p className="field__hint transcript-input__count" id="answer-transcript-count">{/* the counter line */}
        {p.value.length.toLocaleString()} / {MAX_TRANSCRIPT_CHARS.toLocaleString()} characters{/* letters used and allowed */}
      </p>{/* end of the "field__hint" part */}
    </section> // end of the "card" part
  ); // end of the returned result
} // end of TranscriptInput function
