import type { KeyPointScore } from "../../domain/types";
import { usePointExplanation } from "../../viewmodels/usePointExplanation";

/** Words weaker than this share of the strongest word are not marked. */
const MARK_FROM = 0.2;
const STRONG_FROM = 0.6;

/** The quoted part of the answer, with a "Why?" button that marks the words the model reacted to. */
export default function PointEvidence({ point }: { point: KeyPointScore }) {
  const vm = usePointExplanation(point);
  const shown = vm.open ? vm.result : null;
  const against = shown?.words.some((w) => w.weight <= -MARK_FROM);

  return (
    <>
      <span className="checklist__evidence">
        “
        {shown
          ? shown.words.map((w, i) => (
              <span key={i}>
                {i > 0 && " "}
                {w.weight >= MARK_FROM ? (
                  <mark className={`why__word${w.weight >= STRONG_FROM ? " why__word--strong" : ""}`}>{w.text}</mark>
                ) : w.weight <= -MARK_FROM ? (
                  <span className="why__word--against">{w.text}</span>
                ) : (
                  w.text
                )}
              </span>
            ))
          : point.evidence}
        ”
      </span>
      <button type="button" className="why__btn" aria-expanded={vm.open} disabled={vm.loading} onClick={() => void vm.toggle()}>
        {vm.loading ? "Checking the words…" : vm.error ? "Try again" : vm.open ? "Hide why" : "Why?"}
        <span className="visually-hidden">: {point.display || point.text}</span>
      </button>
      <span className="why__note" role="status">
        {vm.error}
        {shown && (
          <>
            The marked words did most to make the model read this as{" "}
            {shown.decision === "entailment" ? "stating the point" : "contradicting the point"}; the darkest did the most.
            {against && " Dotted words pulled the other way."} It shows what the model reacted to, not proof that it is right.
          </>
        )}
      </span>
    </>
  );
}
