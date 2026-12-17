import type { KeyPointScore } from "../../domain/types"; // load the type KeyPointScore from our own "types" file
import { usePointExplanation } from "../../viewmodels/usePointExplanation"; // load usePointExplanation from our own "usePointExplanation" file

/** Words weaker than this share of the strongest word are not marked. */
const MARK_FROM = 0.2; // from this strength a word is marked
const STRONG_FROM = 0.6; // from this strength it is marked dark

/** The quoted part of the answer, with a "Why?" button that marks the words the model reacted to. */
export default function PointEvidence({ point }: { point: KeyPointScore }) { // the sentence that shows a key point
  const vm = usePointExplanation(point); // the functions of the "Why?" button
  const shown = vm.open ? vm.result : null; // the explanation, if it is open
  const against = shown?.words.some((w) => w.weight <= -MARK_FROM); // are there words that speak against it?

  return ( // return what to show on screen
    <>{/* group of elements without an extra box */}
      <span className="checklist__evidence">{/* the sentence */}
        “{/* the opening quote mark */}
        {shown // is the explanation open?
          ? shown.words.map((w, i) => ( // then show every word on its own
              <span key={i}>{/* one word */}
                {i > 0 && " "}{/* a space before it, but not before the first */}
                {w.weight >= MARK_FROM ? ( // did it help the decision?
                  <mark className={`why__word${w.weight >= STRONG_FROM ? " why__word--strong" : ""}`}>{w.text}</mark> // mark it
                ) : w.weight <= -MARK_FROM ? ( // did it speak against the decision?
                  <span className="why__word--against">{w.text}</span> // underline it with dots
                ) : ( // otherwise show this
                  w.text // otherwise the plain word
                )}{/* end of this part */}
              </span> // end of this span element
            )) // end of this part
          : point.evidence}{/* the plain sentence */}
        ”{/* the closing quote mark */}
      </span>{/* end of the "checklist__evidence" part */}
      <button type="button" className="why__btn" aria-expanded={vm.open} disabled={vm.loading} onClick={() => void vm.toggle()}>{/* the "Why?" button */}
        {vm.loading ? "Checking the words…" : vm.error ? "Try again" : vm.open ? "Hide why" : "Why?"}{/* its text depends on the state */}
        <span className="visually-hidden">: {point.display || point.text}</span>{/* more text for screen readers */}
      </button>{/* end of the "why__btn" part */}
      <span className="why__note" role="status">{/* the explanation, also read by screen readers */}
        {vm.error}{/* the error text, if there is one */}
        {shown && ( // is the explanation open?
          <>{/* group of elements without an extra box */}
            The marked words did most to make the model read this as{" "}{/* says what the marks mean */}
            {shown.decision === "entailment" ? "stating the point" : "contradicting the point"}; the darkest did the most.{/* covered or contradicted */}
            {against && " Dotted words pulled the other way."} It shows what the model reacted to, not proof that it is right.{/* a note about dotted words and the limits */}
          </> // end of the group of elements
        )}{/* end of this optional part */}
      </span>{/* end of the "why__note" part */}
    </> // end of the group of elements
  ); // end of the returned result
} // end of PointEvidence function
