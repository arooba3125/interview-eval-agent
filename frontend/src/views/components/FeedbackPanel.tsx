import type { AnswerScoreResult, DeliveryMeasurements, DeliveryMetric, TextEmotionResult } from "../../domain/types";
import AnswerQualitySection from "./AnswerQualitySection";
import type { AnswerScoreState } from "../../viewmodels/useAnswerScore";
import PitchContour from "./PitchContour";
import TextEmotionSection from "./TextEmotionSection";
import type { TextEmotionState } from "../../viewmodels/useTextEmotion";

// Per-answer feedback. Every value shown comes from a live model or measurement of the actual
// recording; features that are not implemented say so instead of showing invented values.

const MEASURED_SIGNALS: DeliveryMetric["signal"][] = ["speaking_pace", "long_pauses", "filler_words", "volume", "pitch"];

const MEASURED_LABEL: Record<DeliveryMetric["signal"], string> = {
  speaking_pace: "Speaking pace",
  long_pauses: "Long pauses",
  filler_words: "Filler words",
  volume: "Relative volume",
  pitch: "Pitch variation",
};

const NOT_MEASURED = "Could not calculate: the recording could not be transcribed.";
const SAVED_EARLIER = "Could not calculate: this answer was saved before the app measured this.";

function measuredValue(m: DeliveryMetric): string {
  if (m.status !== "measured" || m.value === null) return "Could not calculate";
  switch (m.signal) {
    case "speaking_pace":
      return `${m.value} words/min`;
    case "long_pauses":
      return m.value === 1 ? "1 pause of 3 s or more" : `${m.value} pauses of 3 s or more`;
    case "filler_words":
      return m.value === 1 ? "1 filler word" : `${m.value} filler words`;
    case "pitch":
      return `${String(m.value).charAt(0).toUpperCase()}${String(m.value).slice(1)} (${m.details.range_st} semitones)`;
    default:
      return `${String(m.value).charAt(0).toUpperCase()}${String(m.value).slice(1)}`;
  }
}

interface FillerEventDetail {
  kind: string;
  start_s: number;
}

function clock(s: number): string {
  const t = Math.floor(s);
  return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`;
}

/** Where the detected "uh" / "um" sounds are (filler model only). */
function fillerTimes(m: DeliveryMetric): string | null {
  const events = (m.details as { events?: FillerEventDetail[] } | undefined)?.events;
  if (m.signal !== "filler_words" || m.status !== "measured" || !events?.length) return null;
  const shown = events.slice(0, 8).map((e) => `${clock(e.start_s)} (${e.kind})`);
  return `Heard at ${shown.join(", ")}${events.length > 8 ? ` and ${events.length - 8} more` : ""}.`;
}

/** The pitch curve of the answer, when pitch was measured. */
function pitchContour(m: DeliveryMetric) {
  const c = (m.details as { contour?: { start_s: number; end_s: number; semitones: (number | null)[] } } | undefined)?.contour;
  if (m.signal !== "pitch" || m.status !== "measured" || !c) return null;
  return <PitchContour values={c.semitones} startS={c.start_s} endS={c.end_s} />;
}

/** Delivery measured from the candidate's actual recording; "could not calculate" when unreliable. */
function MeasuredDeliverySection({ report, H }: { report: DeliveryMeasurements | null; H: "h3" | "h4" }) {
  const metrics = MEASURED_SIGNALS.map(
    (signal) =>
      report?.metrics.find((m) => m.signal === signal) ??
      ({ signal, status: "not_available", value: null, unit: "", note: report ? SAVED_EARLIER : NOT_MEASURED, details: {} } as DeliveryMetric),
  );
  return (
    <section className="feedback__section" aria-label="Delivery observations">
      <div className="feedback__head">
        <H className="feedback__title">Delivery observations</H>
        <span className="badge badge--measured">Measured</span>
      </div>
      <dl className="observations">
        {metrics.map((m) => (
          <div key={m.signal} className={`observation${m.status === "measured" ? "" : " observation--na"}`}>
            <dt>{MEASURED_LABEL[m.signal]}</dt>
            <dd>
              <span className="observation__value">{measuredValue(m)}</span>
              <span className="observation__note">
                {m.status === "measured" ? m.note : m.note.replace(/^Could not calculate:\s*/i, "Reason: ")}
              </span>
              {fillerTimes(m) && <span className="observation__note">{fillerTimes(m)}</span>}
              {pitchContour(m)}
            </dd>
          </div>
        ))}
      </dl>
      <details className="transcript">
        <summary>How these are measured</summary>
        <ul className="small">
          <li>
            <strong>Speaking pace:</strong> words per minute, excluding filler words. 120–160 is a common
            comfortable range.
          </li>
          <li>
            <strong>Long pauses:</strong> gaps of 3 seconds or more between words.
          </li>
          <li>
            <strong>Filler words:</strong> “uh” and “um” detected from the audio by a speech model (from the
            transcript if the model is not installed), plus “you know” and “I mean” from the transcript.
          </li>
          <li>
            <strong>Relative volume:</strong> the last third of the answer compared with the first; a change of 6 dB
            or more is reported.
          </li>
          <li>
            <strong>Pitch variation:</strong> how far your pitch moves around your own middle pitch, so high and low
            voices compare fairly. 3.5 to 7 semitones is typical when people speak freely; under 3 is called narrow. Rising
            phrase endings are counted, not judged: they are normal in questions, lists and many accents.
          </li>
          <li>Not calculated when the answer is too short or the transcript is uncertain.</li>
        </ul>
      </details>
    </section>
  );
}

interface Props {
  /** Heading level of the panel's own section headings. */
  headingLevel?: 3 | 4;
  /**
   * Delivery measured from the actual recording. null: could not be measured;
   * undefined: not measured for this answer (saved by an older version).
   */
  measuredDelivery?: DeliveryMeasurements | null;
  /** The reviewed transcript (interview screen only; the text is not stored). */
  transcript?: string;
  /** Live text emotion analysis (interview screen). */
  textEmotion?: { state: TextEmotionState; onRetry: () => void };
  /** Stored text emotion result (report page). */
  storedTextEmotion?: TextEmotionResult | null;
  /** Live answer scoring (interview screen). */
  answerScore?: { state: AnswerScoreState; onRetry: () => void };
  /** Stored answer score (report page). */
  storedAnswerScore?: AnswerScoreResult | null;
}

/**
 * Feedback for one answer: transcript, answer quality, measured delivery
 * and the experimental text emotion analysis with suggestions from its detected labels.
 */
export default function FeedbackPanel({
  headingLevel = 3,
  measuredDelivery,
  transcript,
  textEmotion,
  storedTextEmotion,
  answerScore,
  storedAnswerScore,
}: Props) {
  const H = `h${headingLevel}` as "h3" | "h4";

  return (
    <div className="feedback">
      {transcript !== undefined && (
        <section className="feedback__section" aria-label="Transcript">
          <details className="transcript">
            <summary>Transcript</summary>
            {transcript ? <p>{transcript}</p> : <p className="muted">No transcript was submitted for this answer.</p>}
          </details>
        </section>
      )}

      {answerScore ? (
        <AnswerQualitySection state={answerScore.state} onRetry={answerScore.onRetry} headingLevel={headingLevel} />
      ) : (
        <AnswerQualitySection stored={storedAnswerScore ?? null} headingLevel={headingLevel} />
      )}

      {measuredDelivery === undefined ? (
        <section className="feedback__section" aria-label="Delivery observations">
          <div className="feedback__head">
            <H className="feedback__title">Delivery observations</H>
            <span className="badge badge--unavailable">Not available</span>
          </div>
          <p className="muted">Not measured for this answer.</p>
        </section>
      ) : (
        <MeasuredDeliverySection report={measuredDelivery} H={H} />
      )}

      {textEmotion ? (
        <TextEmotionSection state={textEmotion.state} onRetry={textEmotion.onRetry} headingLevel={headingLevel} />
      ) : (
        <TextEmotionSection stored={storedTextEmotion ?? null} headingLevel={headingLevel} />
      )}
    </div>
  );
}
