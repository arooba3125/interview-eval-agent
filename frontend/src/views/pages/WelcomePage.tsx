import { Link } from "react-router-dom";
import { usePageTitle } from "../hooks/usePageTitle";
import { useSessionHistory } from "../../viewmodels/useSessionHistory";
import PracticeNext from "../components/PracticeNext";
import SessionCard from "../components/SessionCard";

const STEPS = [
  { title: "Choose an interview", text: "Role, experience level and interview type." },
  { title: "Check your devices", text: "Test your microphone and, optionally, your camera." },
  { title: "Answer out loud", text: "Record each answer. Replay and re-record before you submit." },
  { title: "Review", text: "Answers are analysed while you go on. Your full report is ready at the end." },
];

// Inline icons (24x24, stroke): no icon library needed.
const ICONS: Record<string, string> = {
  code: "M8 7l-5 5 5 5M16 7l5 5-5 5M13.5 4l-3 16",
  chat: "M4 5h16v11H9l-5 4V5ZM8 9h8M8 12h5",
  mix: "M3 7h4l10 10h4M3 17h4l3-3M14 10l3-3h4M18 4l3 3-3 3M18 14l3 3-3 3",
  transcript: "M4 6h16M4 10h16M4 14h10M4 18h7",
  quality: "M9 12l2 2 4-4M12 3l7 4v5c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V7l7-4Z",
  delivery: "M3 12h3l3-7 4 14 3-7h5",
  fillers: "M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3Zm7 9a7 7 0 0 1-14 0m7 7v2",
  emotion: "M8 14s1.5 2 4 2 4-2 4-2M9 9h.01M15 9h.01M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z",
  gaze: "M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Zm10 3a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z",
};

const SCENARIOS = [
  { type: "technical", icon: "code", title: "Technical interview", text: "Explain concepts and trade-offs for your role." },
  { type: "behavioural", icon: "chat", title: "Behavioural interview", text: "Tell structured stories from your experience." },
  { type: "mixed", icon: "mix", title: "Mixed interview", text: "A bit of both, like a real first round." },
];

const FEATURES = [
  { icon: "quality", title: "Answer quality", text: "Key points you covered and missed, and STAR structure for behavioural answers." },
  { icon: "transcript", title: "Transcript", text: "Speech-to-text with Whisper, on your own computer." },
  { icon: "fillers", title: "Filler sounds", text: "Every \"uh\" and \"um\", heard in the audio and shown with its time." },
  { icon: "delivery", title: "Delivery", text: "Speaking pace, long pauses, pitch variation and volume changes." },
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
          <p className="hero__eyebrow">AI interview coach</p>
          <h1 ref={headingRef} tabIndex={-1} className="hero__title">
            Walk into your next interview <span className="hero__accent">ready.</span>
          </h1>
          <p className="lead">
            Practise out loud, get feedback on what you said and how you said it, then try again. Your recordings
            are analysed on this computer.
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
        <div className="demo" role="img" aria-label="Illustration of a practice interview with feedback on pace, key points and filler words">
          <div className="demo__stage">
            <span className="demo__tag">Example</span>
            <svg className="demo__person" viewBox="0 0 120 100" aria-hidden="true">
              <circle cx="60" cy="38" r="20" />
              <path d="M18 100c2-26 20-36 42-36s40 10 42 36Z" />
            </svg>
            <p className="demo__question">Tell me about a project you are proud of.</p>
          </div>
          <span className="demo__chip demo__chip--a">
            <strong>142</strong> words per minute
          </span>
          <span className="demo__chip demo__chip--b">
            <strong>3 of 4</strong> key points
          </span>
          <span className="demo__chip demo__chip--c">
            <strong>2</strong> filler words
          </span>
        </div>
      </section>

      <PracticeNext records={history.shown} />

      <section aria-labelledby="scenario-title">
        <h2 id="scenario-title">What do you want to practise?</h2>
        <ul className="scenario-grid">
          {SCENARIOS.map((s) => (
            <li key={s.type}>
              <Link to={`/setup?type=${s.type}`} className={`scenario scenario--${s.type}`}>
                <span className="scenario__icon">
                  <Icon name={s.icon} />
                </span>
                <span className="scenario__title">{s.title}</span>
                <span className="scenario__text">{s.text}</span>
                <span className="scenario__go" aria-hidden="true">
                  Practise →
                </span>
              </Link>
            </li>
          ))}
        </ul>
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
