import { Link } from "react-router-dom"; // load Link from page navigation tools
import { usePageTitle } from "../hooks/usePageTitle"; // load usePageTitle from our own "usePageTitle" file
import { useSessionHistory } from "../../viewmodels/useSessionHistory"; // load useSessionHistory from our own "useSessionHistory" file
import PracticeNext from "../components/PracticeNext"; // load PracticeNext from our own "PracticeNext" file
import SessionCard from "../components/SessionCard"; // load SessionCard from our own "SessionCard" file

const STEPS = [ // the four steps that are explained
  { title: "Choose an interview", text: "Role, experience level and interview type." }, // first step
  { title: "Check your devices", text: "Test your microphone and, optionally, your camera." }, // second step
  { title: "Answer out loud", text: "Record each answer. Replay and re-record before you submit." }, // third step
  { title: "Review", text: "Answers are analysed while you go on. Your full report is ready at the end." }, // fourth step
]; // end of STEPS

// Inline icons (24x24, stroke): no icon library needed.
const ICONS: Record<string, string> = { // the lines of each small drawing
  code: "M8 7l-5 5 5 5M16 7l5 5-5 5M13.5 4l-3 16", // drawing for technical
  chat: "M4 5h16v11H9l-5 4V5ZM8 9h8M8 12h5", // drawing for behavioural
  mix: "M3 7h4l10 10h4M3 17h4l3-3M14 10l3-3h4M18 4l3 3-3 3M18 14l3 3-3 3", // drawing for mixed
  transcript: "M4 6h16M4 10h16M4 14h10M4 18h7", // drawing for the spoken text
  quality: "M9 12l2 2 4-4M12 3l7 4v5c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V7l7-4Z", // drawing for answer quality
  delivery: "M3 12h3l3-7 4 14 3-7h5", // drawing for the way of speaking
  fillers: "M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3Zm7 9a7 7 0 0 1-14 0m7 7v2", // drawing for filler sounds
  emotion: "M8 14s1.5 2 4 2 4-2 4-2M9 9h.01M15 9h.01M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z", // drawing for emotion
  gaze: "M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Zm10 3a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z", // drawing for the eye direction
}; // end of ICONS

const SCENARIOS = [ // the three kinds of interview
  { type: "technical", icon: "code", title: "Technical interview", text: "Explain concepts and trade-offs for your role." }, // the technical one
  { type: "behavioural", icon: "chat", title: "Behavioural interview", text: "Tell structured stories from your experience." }, // the behavioural one
  { type: "mixed", icon: "mix", title: "Mixed interview", text: "A bit of both, like a real first round." }, // both together
]; // end of SCENARIOS

const FEATURES = [ // what the report contains
  { icon: "quality", title: "Answer quality", text: "Key points you covered and missed, and STAR structure for behavioural answers." }, // the quality of the answer
  { icon: "transcript", title: "Transcript", text: "Speech-to-text with Whisper, on your own computer." }, // the spoken text
  { icon: "fillers", title: "Filler sounds", text: "Every \"uh\" and \"um\", heard in the audio and shown with its time." }, // the filler sounds
  { icon: "delivery", title: "Delivery", text: "Speaking pace, long pauses, pitch variation and volume changes." }, // the way of speaking
  { icon: "emotion", title: "Text emotion", text: "Emotional tone of the wording. Experimental." }, // the emotions in the wording
  { icon: "gaze", title: "Gaze direction", text: "An approximate visual observation from your camera. Optional." }, // the direction of the eyes
]; // end of FEATURES

function Icon({ name }: { name: string }) { // shows one small drawing
  return ( // return what to show on screen
    <svg viewBox="0 0 24 24" className="icon" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">{/* the frame of the drawing */}
      <path d={ICONS[name]} />{/* its lines */}
    </svg> // end of the "icon" part
  ); // end of the returned result
} // end of Icon function

export default function WelcomePage() { // the start page
  const headingRef = usePageTitle("Home"); // the title of the page
  const history = useSessionHistory(); // the earlier sessions
  const recent = history.items.slice(0, 2); // the newest two

  return ( // return what to show on screen
    <div className="stack-xl">{/* the page */}
      <section className="hero">{/* the top part */}
        <div className="hero__text">{/* the text side */}
          <p className="hero__eyebrow">AI interview coach</p>{/* the small line above */}
          <h1 ref={headingRef} tabIndex={-1} className="hero__title">{/* the main heading */}
            Walk into your next interview <span className="hero__accent">ready.</span>{/* the heading text */}
          </h1>{/* end of the "hero__title" part */}
          <p className="lead">{/* a short introduction */}
            Practise out loud, get feedback on what you said and how you said it, then try again. Your recordings
            are analysed on this computer.{/* end of the introduction */}
          </p>{/* end of the "lead" part */}
          <div className="btn-row btn-row--start">{/* the row of buttons */}
            <Link to="/setup" className="btn btn--primary btn--lg">{/* a link to the setup page */}
              Start practising{/* the link text */}
            </Link>{/* end of the "btn" part */}
            {history.totalCount > 0 && ( // are there earlier sessions?
              <Link to="/history" className="btn btn--secondary btn--lg">{/* a link to the history page */}
                View history{/* the link text */}
              </Link> // end of the "btn" part
            )}{/* end of this optional part */}
          </div>{/* end of the "btn-row" part */}
        </div>{/* end of the "hero__text" part */}
        <div className="demo" role="img" aria-label="Illustration of a practice interview with feedback on pace, key points and filler words">{/* an example picture */}
          <div className="demo__stage">{/* its stage */}
            <span className="demo__tag">Example</span>{/* the label "Example" */}
            <svg className="demo__person" viewBox="0 0 120 100" aria-hidden="true">{/* the drawing of a person */}
              <circle cx="60" cy="38" r="20" />{/* the head */}
              <path d="M18 100c2-26 20-36 42-36s40 10 42 36Z" />{/* the shoulders */}
            </svg>{/* end of the "demo__person" part */}
            <p className="demo__question">Tell me about a project you are proud of.</p>{/* an example question */}
          </div>{/* end of the "demo__stage" part */}
          <span className="demo__chip demo__chip--a">{/* the first example result */}
            <strong>142</strong> words per minute{/* speaking speed */}
          </span>{/* end of the "demo__chip" part */}
          <span className="demo__chip demo__chip--b">{/* the second example result */}
            <strong>3 of 4</strong> key points{/* key points */}
          </span>{/* end of the "demo__chip" part */}
          <span className="demo__chip demo__chip--c">{/* the third example result */}
            <strong>2</strong> filler words{/* filler words */}
          </span>{/* end of the "demo__chip" part */}
        </div>{/* end of the "demo" part */}
      </section>{/* end of the "hero" part */}

      <PracticeNext records={history.shown} />{/* the advice */}

      <section aria-labelledby="scenario-title">{/* the part with the kinds of interview */}
        <h2 id="scenario-title">What do you want to practise?</h2>{/* its heading */}
        <ul className="scenario-grid">{/* the list */}
          {SCENARIOS.map((s) => ( // go through them
            <li key={s.type}>{/* one kind */}
              <Link to={`/setup?type=${s.type}`} className={`scenario scenario--${s.type}`}>{/* a link that already chooses it */}
                <span className="scenario__icon">{/* the place for the drawing */}
                  <Icon name={s.icon} />{/* the drawing */}
                </span>{/* end of the "scenario__icon" part */}
                <span className="scenario__title">{s.title}</span>{/* its name */}
                <span className="scenario__text">{s.text}</span>{/* its explanation */}
                <span className="scenario__go" aria-hidden="true">{/* the small text below */}
                  Practise →{/* the text */}
                </span>{/* end of the "scenario__go" part */}
              </Link>{/* end of this Link element */}
            </li> // end of this li element
          ))}{/* end of this list */}
        </ul>{/* end of the "scenario-grid" part */}
      </section>{/* end of this section element */}

      <section aria-labelledby="how-title">{/* the part that explains the steps */}
        <h2 id="how-title">How it works</h2>{/* its heading */}
        <ol className="how-grid">{/* the list */}
          {STEPS.map((s, i) => ( // go through the steps
            <li key={s.title} className="card how-card">{/* one step */}
              <span className="how-card__num" aria-hidden="true">{/* its number */}
                {i + 1}{/* starting at 1 */}
              </span>{/* end of the "how-card__num" part */}
              <h3 className="h4">{s.title}</h3>{/* its name */}
              <p>{s.text}</p>{/* its explanation */}
            </li> // end of the "card" part
          ))}{/* end of this list */}
        </ol>{/* end of the "how-grid" part */}
      </section>{/* end of this section element */}

      <section aria-labelledby="feedback-title">{/* the part about the report */}
        <h2 id="feedback-title">What your report covers</h2>{/* its heading */}
        <ul className="feature-grid">{/* the list */}
          {FEATURES.map((f) => ( // go through them
            <li key={f.title} className="card feature-card">{/* one part of the report */}
              <span className="feature-card__icon">{/* the place for the drawing */}
                <Icon name={f.icon} />{/* the drawing */}
              </span>{/* end of the "feature-card__icon" part */}
              <h3 className="h4">{f.title}</h3>{/* its name */}
              <p>{f.text}</p>{/* its explanation */}
            </li> // end of the "card" part
          ))}{/* end of this list */}
        </ul>{/* end of the "feature-grid" part */}
      </section>{/* end of this section element */}

      {recent.length > 0 && ( // are there earlier sessions?
        <section aria-labelledby="recent-title">{/* the part for them */}
          <div className="section-head">{/* its top row */}
            <h2 id="recent-title">Recent sessions</h2>{/* its heading */}
            <Link to="/history">See all</Link>{/* a link to all sessions */}
          </div>{/* end of the "section-head" part */}
          <div className="session-grid">{/* the cards side by side */}
            {recent.map((item) => ( // go through the sessions
              <SessionCard key={item.record.session.id} item={item} /> // one card
            ))}{/* end of this list */}
          </div>{/* end of the "session-grid" part */}
        </section> // end of this section element
      )}{/* end of this optional part */}
    </div> // end of the "stack-xl" part
  ); // end of the returned result
} // end of WelcomePage function
