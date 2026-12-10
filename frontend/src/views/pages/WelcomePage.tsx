import { Link } from "react-router-dom";
import { usePageTitle } from "../hooks/usePageTitle";
import { useSessionHistory } from "../../viewmodels/useSessionHistory";
import SessionCard from "../components/SessionCard";

const STEPS = [
  { title: "Choose an interview", text: "Role, experience level and interview type." },
  { title: "Check your devices", text: "Test your microphone and, optionally, your camera." },
  { title: "Answer out loud", text: "Record each answer. Replay and re-record before you submit." },
  { title: "Review", text: "Answers are analysed while you go on. Your full report is ready at the end." },
];

// Inline icons (24x24, stroke): no icon library needed.
const ICONS: Record<string, string> = {
  transcript: "M4 6h16M4 10h16M4 14h10M4 18h7",
  quality: "M9 12l2 2 4-4M12 3l7 4v5c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V7l7-4Z",
  delivery: "M3 12h3l3-7 4 14 3-7h5",
  fillers: "M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3Zm7 9a7 7 0 0 1-14 0m7 7v2",
  emotion: "M8 14s1.5 2 4 2 4-2 4-2M9 9h.01M15 9h.01M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z",
  gaze: "M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Zm10 3a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z",
};

const FEATURES = [
  { icon: "quality", title: "Answer quality", text: "Key points you covered and missed, and STAR structure for behavioural answers." },
  { icon: "transcript", title: "Transcript", text: "Speech-to-text with Whisper, on your own computer." },
  { icon: "fillers", title: "Filler sounds", text: "Every \"uh\" and \"um\", heard in the audio and shown with its time." },
  { icon: "delivery", title: "Delivery", text: "Speaking pace, long pauses and volume changes." },
  { icon: "emotion", title: "Text emotion", text: "Emotional tone of the wording. Experimental." },
  { icon: "gaze", title: "Gaze direction", text: "An approximate visual observation from your camera. Optional." },
];

function Icon({ name }: { name: string }) {
  return (
    <svg viewBox="0 0 24 24" className="icon" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d={ICONS[name]} />
    </svg>
  );
}

export default function WelcomePage() {
  const headingRef = usePageTitle("Home");
  const history = useSessionHistory();
  const recent = history.items.slice(0, 2);

  return (
    <div className="stack-xl">
      <section className="hero">
        <div className="hero__text">
          <p className="hero__eyebrow">AI interview practice · runs on your computer</p>
          <h1 ref={headingRef} tabIndex={-1} className="hero__title">
            Practise interviews out loud.
          </h1>
          <p className="lead">
            Answer role-based questions out loud. Keep going while your answers are analysed, then get one
            report on what you said and how you said it.
          </p>
          <div className="btn-row btn-row--start">
            <Link to="/setup" className="btn btn--primary btn--lg">
              Start practising
            </Link>
            {history.totalCount > 0 && (
              <Link to="/history" className="btn btn--ghost-light btn--lg">
                View history
              </Link>
            )}
          </div>
        </div>
        <dl className="hero__card hero__facts" aria-label="Session overview">
          <div>
            <dt>Questions</dt>
            <dd>Until you stop</dd>
          </div>
          <div>
            <dt>Per answer</dt>
            <dd>Up to 3 min</dd>
          </div>
          <div>
            <dt>Questions from</dt>
            <dd>Your role and CV</dd>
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
        <h2 id="feedback-title">What your report covers</h2>
        <ul className="feature-grid">
          {FEATURES.map((f) => (
            <li key={f.title} className="card feature-card">
              <span className="feature-card__icon">
                <Icon name={f.icon} />
              </span>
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
