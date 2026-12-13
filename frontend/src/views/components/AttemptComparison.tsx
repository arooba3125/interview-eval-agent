import type { Attempt, AttemptPair } from "../../domain/progress";

interface Row {
  label: string;
  key: keyof Attempt;
  unit: string;
  /** Which direction is an improvement; null when neither is (pace, pausing to think, pitch). */
  better: "more" | "less" | null;
}

const ROWS: Row[] = [
  { label: "Key points covered", key: "coverage", unit: "%", better: "more" },
  { label: "Fillers per minute", key: "fillerRate", unit: "", better: "less" },
  { label: "Long pauses", key: "longPauses", unit: "", better: null },
  { label: "Speaking pace", key: "pace", unit: " wpm", better: null },
  { label: "Pitch range", key: "pitchRange", unit: " semitones", better: null },
];

const show = (v: number | null, unit: string) => (v === null ? "Not measured" : `${v}${unit}`);

function change(row: Row, before: number | null, now: number | null): { text: string; tone: "better" | "worse" | "same" } {
  if (before === null || now === null) return { text: "–", tone: "same" };
  const d = Math.round((now - before) * 10) / 10;
  if (d === 0) return { text: "No change", tone: "same" };
  const text = `${d > 0 ? "+" : "−"}${Math.abs(d)}${row.unit}`;
  if (!row.better) return { text, tone: "same" };
  const tone = d > 0 === (row.better === "more") ? "better" : "worse";
  return { text: `${text}, ${tone}`, tone };
}

/** This attempt beside the previous attempt at the same question. */
export default function AttemptComparison({ previous, current, number }: AttemptPair) {
  return (
    <section className="feedback__section" aria-label="Compared with your last attempt">
      <div className="feedback__head">
        <h4 className="feedback__title">Compared with your last attempt</h4>
        <span className="badge badge--progress">Attempt {number}</span>
      </div>
      <div className="table-scroll">
        <table className="data-table">
          <thead>
            <tr>
              <th scope="col">Measure</th>
              <th scope="col">Last time</th>
              <th scope="col">This time</th>
              <th scope="col">Change</th>
            </tr>
          </thead>
          <tbody>
            {ROWS.map((row) => {
              const c = change(row, previous[row.key], current[row.key]);
              return (
                <tr key={row.key}>
                  <th scope="row">{row.label}</th>
                  <td>{show(previous[row.key], row.unit)}</td>
                  <td>{show(current[row.key], row.unit)}</td>
                  <td className={`change change--${c.tone}`}>{c.text}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
