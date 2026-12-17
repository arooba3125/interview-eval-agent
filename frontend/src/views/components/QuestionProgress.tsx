interface Props { // the inputs this component accepts
  current: number; // 1-based
  /** null: the interview continues until the candidate ends it. */
  total: number | null; // how many questions there are
  answered: number; // how many are answered
} // end of Props

/** "Question 2 of 4" with a segmented bar, or "Question 5 · 4 answered" for an open-ended interview. */
export default function QuestionProgress({ current, total, answered }: Props) { // shows how far the interview is
  if (total === null) { // is there no fixed number?
    return ( // return what to show on screen
      <div className="q-progress">{/* the frame */}
        <p className="q-progress__label" aria-live="polite">{/* the line, also read by screen readers */}
          Question {current}{/* the number of the question */}
          <span className="q-progress__answered">{/* the second part of the line */}
            {" "}· {answered} answered{/* how many are answered */}
          </span>{/* end of the "q-progress__answered" part */}
        </p>{/* end of the "q-progress__label" part */}
        <p className="q-progress__hint">Continue as long as you like, then select End interview.</p>{/* how to end the interview */}
      </div> // end of the "q-progress" part
    ); // end of the returned result
  } // end of this if check
  return ( // return what to show on screen
    <div className="q-progress">{/* the frame */}
      <p className="q-progress__label" id="q-progress-label">{/* the line above the bar */}
        Question {current} of {total}{/* for example "Question 2 of 4" */}
      </p>{/* end of the "q-progress__label" part */}
      <div // the bar
        className="q-progress__bar" // its look
        role="progressbar" // tell screen readers it is a progress bar
        aria-labelledby="q-progress-label" // named by the line above
        aria-valuemin={0} // the lowest value
        aria-valuemax={total} // the highest value
        aria-valuenow={answered} // the value now
        aria-valuetext={`${answered} of ${total} answered`} // the value in words
      >{/* end of this div element */}
        {Array.from({ length: total }, (_, i) => ( // one piece for each question
          <span // one piece
            key={i} // its number, needed by React
            className={`q-progress__seg${i < answered ? " is-done" : i === current - 1 ? " is-current" : ""}`} // done, now, or still to come
          /> // end of this span element
        ))}{/* end of this small function */}
      </div>{/* end of this div element */}
    </div> // end of the "q-progress" part
  ); // end of the returned result
} // end of QuestionProgress function
