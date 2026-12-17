import { Link, useNavigate } from "react-router-dom"; // load Link, useNavigate from page navigation tools
import type { Focus, Recommendation } from "../../domain/recommendations"; // load the types Focus, Recommendation from our own "recommendations" file
import type { SessionRecord } from "../../domain/types"; // load the type SessionRecord from our own "types" file
import { usePracticeNext } from "../../viewmodels/usePracticeNext"; // load usePracticeNext from our own "usePracticeNext" file

const FOCUS_LABEL: Record<Focus, string> = { // the name of each kind of advice
  content: "Content", // about what was said
  structure: "Structure", // about the order of a story
  fillers: "Filler words", // about "um" and "uh"
  pace: "Pace", // about speed
  pitch: "Intonation", // about voice movement
  variety: "Something new", // about trying something new
}; // end of FOCUS_LABEL

/** Up to three things to practise, each with the reason and one button to start. */
export default function PracticeNext({ records }: { records: SessionRecord[] }) { // the "Practise this next" part
  const vm = usePracticeNext(records); // its data and functions
  const navigate = useNavigate(); // lets us change the page
  if (!vm.hasAnswers) return null; // show nothing without answers

  async function start(r: Recommendation) { // when the user presses a button
    const id = await vm.start(r); // make the new session
    if (id) navigate(`/interview/${id}`); // open it
  } // end of start function

  return ( // return what to show on screen
    <section className="stack-md no-print" aria-labelledby="next-practice-title">{/* the section */}
      <div>{/* a box to group content */}
        <h2 id="next-practice-title">Practise this next</h2>{/* its heading */}
        <p className="muted">Based on your most recent answers.</p>{/* a short note */}
      </div>{/* end of this div element */}
      {vm.recommendations.length === 0 ? ( // is there no advice?
        <div className="card next-card next-card--clear">{/* a box for that */}
          <p>Nothing stands out in your recent answers. New questions are the best way to keep improving.</p>{/* the text */}
          <Link to="/setup" className="btn btn--primary">{/* a link to the setup page */}
            Start a new interview{/* the link text */}
          </Link>{/* end of the "btn" part */}
        </div> // end of the "card" part
      ) : ( // otherwise show this
        <ul className="next-grid">{/* the list of advice */}
          {vm.recommendations.map((r) => ( // go through the advice
            <li key={r.focus} className="card next-card">{/* one box */}
              <p className="eyebrow">{FOCUS_LABEL[r.focus]}</p>{/* what it is about */}
              <h3 className="h4">{r.title}</h3>{/* its heading */}
              <p>{r.reason}</p>{/* its reason */}
              {r.retry && <p className="next-card__question">{r.retry.question.text}</p>}{/* the question to repeat */}
              {r.retry && vm.canRetry ? ( // can the question be repeated?
                <button type="button" className="btn btn--primary btn--sm" onClick={() => void start(r)}>{/* the button */}
                  Try this question again<span className="visually-hidden">: {r.retry.question.text}</span>{/* the button text */}
                </button> // end of the "btn" part
              ) : ( // otherwise show this
                <Link to={`/setup?type=${r.interviewType}`} className="btn btn--primary btn--sm">{/* otherwise a link to the setup page */}
                  Start a {r.interviewType} interview{/* the link text */}
                </Link> // end of the "btn" part
              )}{/* end of this part */}
            </li> // end of the "card" part
          ))}{/* end of this list */}
        </ul> // end of the "next-grid" part
      )}{/* end of this part */}
      {vm.error && ( // was there an error?
        <p className="field__error" role="alert">{/* read it aloud at once in screen readers */}
          {vm.error}{/* the error text */}
        </p> // end of the "field__error" part
      )}{/* end of this optional part */}
    </section> // end of the "stack-md" part
  ); // end of the returned result
} // end of PracticeNext function
