import type { AnswerScoreResult, KeyPointScore } from "../../domain/types";
import type { AnswerScoreState } from "../../viewmodels/useAnswerScore";
import PointEvidence from "./PointEvidence";
import StatusMessage from "./StatusMessage";

const LEVEL_LABEL: Record<NonNullable<AnswerScoreResult["knowledge_level"]>, string> = {
  limited: "Limited",
  basic: "Basic",
  intermediate: "Intermediate",
  advanced: "Advanced",
};

const STAR_LABELS = ["Situation", "Task", "Action", "Result"];

function count(points: KeyPointScore[]) {
  return `${points.filter((p) => p.covered).length} of ${points.length}`;
}

function Tile({ label, value, tone }: { label: string; value: string; tone?: "good" | "warn" }) {
  return (
    <div className={`score-tile${tone ? ` score-tile--${tone}` : ""}`}>
      <span className="score-tile__label">{label}</span>
      <span className="score-tile__value">{value}</span>
    </div>
  );
}

function PointList({ points, labels }: { points: KeyPointScore[]; labels?: string[] }) {
  return (
    <ul className="checklist">
      {points.map((p, i) => {
        const state = p.covered ? "covered" : p.conflict ? "conflict" : "missing";
        return (
          <li key={p.text} className={`checklist__item checklist__item--${state}`}>
            <span className="checklist__icon" aria-hidden="true">
              {p.covered ? "✓" : p.conflict ? "!" : ""}
            </span>
            <span>
              <span className="visually-hidden">
                {p.covered ? "Covered: " : p.conflict ? "Possible conflict: " : "Not covered: "}
              </span>
              {labels ? <strong>{labels[i]}. </strong> : null}
              {p.display || p.text}
              {p.evidence &&
                (p.covered || p.conflict) &&
                (labels ? <span className="checklist__evidence">“{p.evidence}”</span> : <PointEvidence point={p} />)}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

function ScoreBody({ r }: { r: AnswerScoreResult }) {
  const core = r.key_points.filter((p) => p.level === "core");
  const advanced = r.key_points.filter((p) => p.level === "advanced");
  const conflicts = r.key_points.filter((p) => p.conflict).length;

  return (
    <div className="stack-md">
      <div className="score-tiles">
        {r.on_topic !== null && (
          <Tile label="Relevance" value={r.on_topic ? "On topic" : "Possibly off topic"} tone={r.on_topic ? "good" : "warn"} />
        )}
        {r.kind === "technical" && r.knowledge_level && (
          <Tile label="Knowledge level" value={LEVEL_LABEL[r.knowledge_level]} />
        )}
        {core.length > 0 && <Tile label="Key points" value={count(core)} />}
        {advanced.length > 0 && <Tile label="Deeper points" value={count(advanced)} />}
        {r.kind === "behavioural" && r.star.length > 0 && <Tile label="STAR structure" value={count(r.star)} />}
        {conflicts > 0 && <Tile label="To double-check" value={String(conflicts)} tone="warn" />}
      </div>

      {r.kind === "unknown" ? (
        <p className="muted">There are no reference points for this question, so only relevance is shown.</p>
      ) : (
        <>
          {r.kind === "behavioural" && r.star.length > 0 && (
            <div>
              <p className="concepts__title">Structure</p>
              <PointList points={r.star} labels={STAR_LABELS} />
            </div>
          )}
          <div>
            <p className="concepts__title">Key points</p>
            <PointList points={core} />
          </div>
          {advanced.length > 0 && (
            <details className="transcript">
              <summary>Deeper points ({count(advanced)})</summary>
              <PointList points={advanced} />
            </details>
          )}
        </>
      )}

      <div>
        <p className="concepts__title">Suggestions</p>
        {r.suggestions.length ? (
          <ul className="suggestions suggestions--plain">
            {r.suggestions.map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ul>
        ) : (
          <p className="muted">No suggestions: the answer covers the reference points.</p>
        )}
      </div>
    </div>
  );
}

interface Props {
  /** Live scoring on the interview screen. */
  state?: AnswerScoreState;
  onRetry?: () => void;
  /** A stored result (report page). null = it did not run or did not complete for this answer. */
  stored?: AnswerScoreResult | null;
  headingLevel?: 3 | 4;
}

/** Answer content compared with the question's reference key points. */
export default function AnswerQualitySection({ state, onRetry, stored, headingLevel = 3 }: Props) {
  const H = `h${headingLevel}` as "h3" | "h4";
  const status = state ? state.status : stored ? "success" : "unavailable";
  const result = state ? state.result : stored ?? null;

  return (
    <section className="feedback__section" aria-label="Answer quality" aria-busy={status === "loading"}>
      <div className="feedback__head">
        <H className="feedback__title">Answer quality</H>
        <span className="badge badge--measured">Estimated</span>
      </div>

      {(status === "idle" || status === "skipped") && <p className="muted">No transcript to score.</p>}
      {status === "unavailable" && <p className="muted">Not available for this answer.</p>}
      {status === "loading" && <StatusMessage variant="loading" compact title="Scoring your answer…" />}
      {status === "error" && state && (
        <StatusMessage
          variant="error"
          compact
          title="Answer scoring did not complete"
          actions={
            onRetry && (
              <button type="button" className="btn btn--secondary btn--sm" onClick={onRetry}>
                Try again
              </button>
            )
          }
        >
          {state.error}
        </StatusMessage>
      )}
      {status === "success" && result && <ScoreBody r={result} />}

      <p className="cue-notice">
        Compared with reference key points by language models. An estimate: correct points phrased differently can be
        missed.
      </p>
    </section>
  );
}
