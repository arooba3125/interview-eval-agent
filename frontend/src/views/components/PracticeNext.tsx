import { Link, useNavigate } from "react-router-dom";
import type { Focus, Recommendation } from "../../domain/recommendations";
import type { SessionRecord } from "../../domain/types";
import { usePracticeNext } from "../../viewmodels/usePracticeNext";

const FOCUS_LABEL: Record<Focus, string> = {
  content: "Content",
  structure: "Structure",
  fillers: "Filler words",
  pace: "Pace",
  pitch: "Intonation",
  variety: "Something new",
};

/** Up to three things to practise, each with the reason and one button to start. */
export default function PracticeNext({ records }: { records: SessionRecord[] }) {
  const vm = usePracticeNext(records);
  const navigate = useNavigate();
  if (!vm.hasAnswers) return null;

  async function start(r: Recommendation) {
    const id = await vm.start(r);
    if (id) navigate(`/interview/${id}`);
  }

  return (
    <section className="stack-md no-print" aria-labelledby="next-practice-title">
      <div>
        <h2 id="next-practice-title">Practise this next</h2>
        <p className="muted">Based on your most recent answers.</p>
      </div>
      {vm.recommendations.length === 0 ? (
        <div className="card next-card next-card--clear">
          <p>Nothing stands out in your recent answers. New questions are the best way to keep improving.</p>
          <Link to="/setup" className="btn btn--primary">
            Start a new interview
          </Link>
        </div>
      ) : (
        <ul className="next-grid">
          {vm.recommendations.map((r) => (
            <li key={r.focus} className="card next-card">
              <p className="eyebrow">{FOCUS_LABEL[r.focus]}</p>
              <h3 className="h4">{r.title}</h3>
              <p>{r.reason}</p>
              {r.retry && <p className="next-card__question">{r.retry.question.text}</p>}
              {r.retry && vm.canRetry ? (
                <button type="button" className="btn btn--primary btn--sm" onClick={() => void start(r)}>
                  Try this question again<span className="visually-hidden">: {r.retry.question.text}</span>
                </button>
              ) : (
                <Link to={`/setup?type=${r.interviewType}`} className="btn btn--primary btn--sm">
                  Start a {r.interviewType} interview
                </Link>
              )}
            </li>
          ))}
        </ul>
      )}
      {vm.error && (
        <p className="field__error" role="alert">
          {vm.error}
        </p>
      )}
    </section>
  );
}
