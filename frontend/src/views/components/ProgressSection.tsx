import type { ProgressPoint } from "../../domain/progress";
import TrendChart, { type TrendPoint } from "./TrendChart";

const dateFmt = new Intl.DateTimeFormat(undefined, { dateStyle: "medium" });

function series(points: ProgressPoint[], key: "coverage" | "pace" | "fillerRate" | "pitchRange"): TrendPoint[] {
  return points.flatMap((p) => {
    const value = p[key];
    return value === null ? [] : [{ id: p.sessionId, date: p.date, label: p.role, value }];
  });
}

/** Trends over the saved sessions. A chart needs at least two measured sessions. */
export default function ProgressSection({ points }: { points: ProgressPoint[] }) {
  if (points.length === 0) return null;
  const coverage = series(points, "coverage");
  const fillers = series(points, "fillerRate");
  const pace = series(points, "pace");
  const pitch = series(points, "pitchRange");

  return (
    <section className="stack-md" aria-labelledby="progress-title">
      <h2 id="progress-title">Your progress</h2>
      {![coverage, fillers, pace, pitch].some((s) => s.length >= 2) ? (
        <p className="muted">Finish one more interview to see how your results change.</p>
      ) : (
        <>
          <div className="trend-grid">
            {coverage.length >= 2 && <TrendChart title="Key points covered" unit="%" points={coverage} max={100} />}
            {fillers.length >= 2 && <TrendChart title="Fillers per minute" unit="" points={fillers} />}
            {pace.length >= 2 && (
              <TrendChart
                title="Speaking pace"
                unit=" wpm"
                points={pace}
                band={{ from: 120, to: 160, label: "Shaded: 120–160 wpm, a common comfortable range." }}
              />
            )}
            {pitch.length >= 2 && (
              <TrendChart
                title="Pitch range"
                unit=" semitones"
                points={pitch}
                band={{ from: 3.5, to: 7, label: "Shaded: 3.5–7 semitones, typical when people speak freely." }}
              />
            )}
          </div>
          <details className="transcript">
            <summary>Show as a table</summary>
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th scope="col">Session</th>
                    <th scope="col">Key points</th>
                    <th scope="col">Fillers per minute</th>
                    <th scope="col">Pace</th>
                    <th scope="col">Pitch range</th>
                  </tr>
                </thead>
                <tbody>
                  {points.map((p) => (
                    <tr key={p.sessionId}>
                      <th scope="row">
                        {dateFmt.format(new Date(p.date))}, {p.role}
                      </th>
                      <td>{p.coverage === null ? "Not scored" : `${p.coverage}%`}</td>
                      <td>{p.fillerRate ?? "Not measured"}</td>
                      <td>{p.pace === null ? "Not measured" : `${p.pace} wpm`}</td>
                      <td>{p.pitchRange === null ? "Not measured" : `${p.pitchRange} semitones`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
          <p className="muted small">
            Questions differ between sessions, so small changes are normal. Repeats of a single question are not included.
          </p>
        </>
      )}
    </section>
  );
}
