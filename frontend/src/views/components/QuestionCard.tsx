import { leadIn, speechRate } from "../../domain/interviewers";
import type { Interviewer, Question } from "../../domain/types";
import { useSpokenQuestion } from "../../viewmodels/useSpokenQuestion";

interface Props {
  question: Question;
  recording: boolean;
  interviewer?: Interviewer;
  isRetry?: boolean;
}

/** The question, which can also be read aloud. `recording` silences it so it is not recorded. */
export default function QuestionCard({ question, recording, interviewer, isRetry }: Props) {
  const lead = leadIn(interviewer, question, isRetry);
  const voice = useSpokenQuestion(question.id, lead ? `${lead} ${question.text}` : question.text, recording, speechRate(interviewer));
  return (
    <section className="card question-card" aria-labelledby="question-text">
      <p className="eyebrow">
        {question.follow_up_to ? "Follow-up · " : ""}
        {question.topic}
      </p>
      {lead && <p className="question-card__lead">{lead}</p>}
      <h2 id="question-text" className="question-card__text">
        {question.text}
      </h2>
      {question.follow_up_to && (
        <p className="question-card__reason">
          <span className="question-card__reason-label">About your answer to:</span> {question.follow_up_to}
        </p>
      )}
      {question.reason && (
        <p className="question-card__reason">
          <span className="question-card__reason-label">
            {question.source === "gemini" ? "Based on your CV:" : "Matched to your text:"}
          </span>{" "}
          “{question.reason}”
        </p>
      )}
      <p className="question-card__hint">{question.follow_up_to ? "A short answer is fine: 30 seconds to a minute." : "Aim for 1–2 minutes."}</p>
      {voice.available && (
        <div className="question-card__voice">
          <button
            type="button"
            className="btn btn--secondary btn--sm"
            onClick={voice.speaking ? voice.stop : voice.read}
            disabled={recording}
          >
            {voice.speaking ? "Stop reading" : "Read aloud"}
          </button>
          <label className="check small">
            <input type="checkbox" checked={voice.auto} onChange={(e) => voice.setAuto(e.target.checked)} />
            <span>Read new questions</span>
          </label>
        </div>
      )}
    </section>
  );
}
