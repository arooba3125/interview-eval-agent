import { Link } from "react-router-dom";
import { usePageTitle } from "../hooks/usePageTitle";
import { useSessionHistory } from "../../viewmodels/useSessionHistory";
import SessionCard from "../components/SessionCard";

const STEPS = [
  { title: "Choose an interview", text: "Role, experience level and interview type." },
  { title: "Check your devices", text: "Test your microphone and, optionally, your camera." },
  { title: "Answer out loud", text: "Record each answer. Replay and re-record before you submit." },
  { title: "Review", text: "Transcript and delivery feedback after every answer." },
];

const FEATURES = [
  { title: "Transcript", text: "Speech-to-text on your own computer." },
  { title: "Delivery", text: "Pace, long pauses, filler words and volume." },
  { title: "Text emotion", text: "Emotional tone of the wording. Experimental." },
  { title: "Gaze direction", text: "Approximate, from your camera. Optional." },
];

export default function WelcomePage() {
  const headingRef = usePageTitle("Home");
  const history = useSessionHistory();
  const recent = history.items.slice(0, 2);

  return (
    <div className="stack-xl">
      <section className="hero">
        <div className="hero__text">
          <h1 ref={headingRef} tabIndex={-1} className="hero__title">
            Practise interviews out loud.
          </h1>
          <p className="lead">
            Answer role-based questions and get feedback on what you said and how you said it.
          </p>
          <div className="btn-row btn-row--start">
            <Link to="/setup" className="btn btn--primary btn--lg">
              Start practising
            </Link>
            {history.totalCount > 0 && (
              <Link to="/history" className="btn btn--secondary btn--lg">
                View history
              </Link>
            )}
          </div>
        </div>
        <dl className="card hero__card hero__facts" aria-label="Session overview">
          <div>
            <dt>Questions</dt>
            <dd>4</dd>
          </div>
          <div>
            <dt>Per answer</dt>
            <dd>Up to 3 min</dd>
          </div>
          <div>
            <dt>Duration</dt>
            <dd>About 15 min</dd>
          </div>
          <div>
            <dt>Camera</dt>
            <dd>Optional</dd>
          </div>
        </dl>
      </section>

      <section aria-labelledby="how-title">
        <h2 id="how-title">How it works</h2>
        <ol className="how-grid">
          {STEPS.map((s, i) => (
            <li key={s.title} className="card how-card">
              <span className="how-card__num" aria-hidden="true">
                {i + 1}
              </span>
              <h3 className="h4">{s.title}</h3>
              <p>{s.text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="feedback-title">
        <h2 id="feedback-title">Feedback</h2>
        <ul className="feature-grid">
          {FEATURES.map((f) => (
            <li key={f.title} className="card feature-card">
              <h3 className="h4">{f.title}</h3>
              <p>{f.text}</p>
            </li>
          ))}
        </ul>
      </section>

      {recent.length > 0 && (
        <section aria-labelledby="recent-title">
          <div className="section-head">
            <h2 id="recent-title">Recent sessions</h2>
            <Link to="/history">See all</Link>
          </div>
          <div className="session-grid">
            {recent.map((item) => (
              <SessionCard key={item.record.session.id} item={item} />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
