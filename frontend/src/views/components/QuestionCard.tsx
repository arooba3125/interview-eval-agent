import { leadIn, speechRate } from "../../domain/interviewers"; // load leadIn, speechRate from our own "interviewers" file
import type { Interviewer, Question } from "../../domain/types"; // load the types Interviewer, Question from our own "types" file
import { useSpokenQuestion } from "../../viewmodels/useSpokenQuestion"; // load useSpokenQuestion from our own "useSpokenQuestion" file

interface Props { // the inputs this component accepts
  question: Question; // the question
  recording: boolean; // is it recording now?
  interviewer?: Interviewer; // the interviewer style
  isRetry?: boolean; // is it a repeated question?
} // end of Props

/** The question, which can also be read aloud. `recording` silences it so it is not recorded. */
export default function QuestionCard({ question, recording, interviewer, isRetry }: Props) { // the card with the question
  const lead = leadIn(interviewer, question, isRetry); // what the interviewer says first
  const voice = useSpokenQuestion(question.id, lead ? `${lead} ${question.text}` : question.text, recording, speechRate(interviewer)); // the voice that reads it aloud
  return ( // return what to show on screen
    <section className="card question-card" aria-labelledby="question-text">{/* the card */}
      <p className="eyebrow">{/* the small line above */}
        {question.follow_up_to ? "Follow-up · " : ""}{/* says if it is a follow-up */}
        {question.topic}{/* the topic */}
      </p>{/* end of the "eyebrow" part */}
      {lead && <p className="question-card__lead">{lead}</p>}{/* the words of the interviewer */}
      <h2 id="question-text" className="question-card__text">{/* the question as heading */}
        {question.text}{/* its text */}
      </h2>{/* end of the "question-card__text" part */}
      {question.follow_up_to && ( // is it a follow-up?
        <p className="question-card__reason">{/* the line about the first question */}
          <span className="question-card__reason-label">About your answer to:</span> {question.follow_up_to}{/* shows the first question */}
        </p> // end of the "question-card__reason" part
      )}{/* end of this optional part */}
      {question.reason && ( // is there a reason for this question?
        <p className="question-card__reason">{/* the line for it */}
          <span className="question-card__reason-label">{/* its name */}
            {question.source === "gemini" ? "Based on your CV:" : "Matched to your text:"}{/* from Gemini or from matching */}
          </span>{" "}{/* end of the name, then a space */}
          “{question.reason}”{/* the line from the CV */}
        </p> // end of the "question-card__reason" part
      )}{/* end of this optional part */}
      <p className="question-card__hint">{question.follow_up_to ? "A short answer is fine: 30 seconds to a minute." : "Aim for 1–2 minutes."}</p>{/* how long the answer should be */}
      {voice.available && ( // can it be read aloud?
        <div className="question-card__voice">{/* the row with the voice buttons */}
          <button // a button
            type="button" // a normal button that does not submit a form
            className="btn btn--secondary btn--sm" // the look of the button
            onClick={voice.speaking ? voice.stop : voice.read} // stop or start the voice
            disabled={recording} // not while recording
          >{/* end of this button element */}
            {voice.speaking ? "Stop reading" : "Read aloud"}{/* the button text */}
          </button>{/* end of this button element */}
          <label className="check small">{/* the switch for automatic reading */}
            <input type="checkbox" checked={voice.auto} onChange={(e) => voice.setAuto(e.target.checked)} />{/* the tick box */}
            <span>Read new questions</span>{/* its text */}
          </label>{/* end of the "check" part */}
        </div> // end of the "question-card__voice" part
      )}{/* end of this optional part */}
    </section> // end of the "card" part
  ); // end of the returned result
} // end of QuestionCard function
