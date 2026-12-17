import type { Attempt, AttemptPair } from "../../domain/progress"; // load the types Attempt, AttemptPair from our own "progress" file

interface Row { // one row of the table
  label: string; // the text of the row
  key: keyof Attempt; // which number it shows
  unit: string; // its unit
  /** Which direction is an improvement; null when neither is (pace, pausing to think, pitch). */
  better: "more" | "less" | null; // is more better, less better, or neither?
} // end of Row

const ROWS: Row[] = [ // all rows of the table
  { label: "Key points covered", key: "coverage", unit: "%", better: "more" }, // row for covered key points
  { label: "Fillers per minute", key: "fillerRate", unit: "", better: "less" }, // row for filler words
  { label: "Long pauses", key: "longPauses", unit: "", better: null }, // row for long pauses
  { label: "Speaking pace", key: "pace", unit: " wpm", better: null }, // row for speaking speed
  { label: "Pitch range", key: "pitchRange", unit: " semitones", better: null }, // row for voice movement
]; // end of ROWS

const show = (v: number | null, unit: string) => (v === null ? "Not measured" : `${v}${unit}`); // turn a number into text

function change(row: Row, before: number | null, now: number | null): { text: string; tone: "better" | "worse" | "same" } { // describe the change between two tries
  if (before === null || now === null) return { text: "–", tone: "same" }; // nothing to compare
  const d = Math.round((now - before) * 10) / 10; // the difference with one decimal
  if (d === 0) return { text: "No change", tone: "same" }; // no difference
  const text = `${d > 0 ? "+" : "−"}${Math.abs(d)}${row.unit}`; // with plus or minus sign and unit
  if (!row.better) return { text, tone: "same" }; // neither better nor worse
  const tone = d > 0 === (row.better === "more") ? "better" : "worse"; // decide if it is better or worse
  return { text: `${text}, ${tone}`, tone }; // give back text and colour
} // end of change function

/** This attempt beside the previous attempt at the same question. */
export default function AttemptComparison({ previous, current, number }: AttemptPair) { // the comparison with the last try
  return ( // return what to show on screen
    <section className="feedback__section" aria-label="Compared with your last attempt">{/* the section */}
      <div className="feedback__head">{/* its top row */}
        <h4 className="feedback__title">Compared with your last attempt</h4>{/* its heading */}
        <span className="badge badge--progress">Attempt {number}</span>{/* the number of this try */}
      </div>{/* end of the "feedback__head" part */}
      <div className="table-scroll">{/* lets wide tables scroll */}
        <table className="data-table">{/* the table */}
          <thead>{/* the head of the table */}
            <tr>{/* the head row */}
              <th scope="col">Measure</th>{/* first column: what was measured */}
              <th scope="col">Last time</th>{/* second column: the last try */}
              <th scope="col">This time</th>{/* third column: this try */}
              <th scope="col">Change</th>{/* fourth column: the change */}
            </tr>{/* end of this tr element */}
          </thead>{/* end of this thead element */}
          <tbody>{/* the body of the table */}
            {ROWS.map((row) => { // go through the rows
              const c = change(row, previous[row.key], current[row.key]); // the change of this row
              return ( // return what to show on screen
                <tr key={row.key}>{/* the row */}
                  <th scope="row">{row.label}</th>{/* its name */}
                  <td>{show(previous[row.key], row.unit)}</td>{/* the old number */}
                  <td>{show(current[row.key], row.unit)}</td>{/* the new number */}
                  <td className={`change change--${c.tone}`}>{c.text}</td>{/* the change with its colour */}
                </tr> // end of this tr element
              ); // end of the returned result
            })}{/* end of this list */}
          </tbody>{/* end of this tbody element */}
        </table>{/* end of the "data-table" part */}
      </div>{/* end of the "table-scroll" part */}
    </section> // end of the "feedback__section" part
  ); // end of the returned result
} // end of AttemptComparison function
