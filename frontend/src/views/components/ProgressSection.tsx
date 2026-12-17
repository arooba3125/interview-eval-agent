import type { ProgressPoint } from "../../domain/progress"; // load the type ProgressPoint from our own "progress" file
import TrendChart, { type TrendPoint } from "./TrendChart"; // load TrendChart,  TrendPoint from our own "TrendChart" file

const dateFmt = new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }); // how dates are written

function series(points: ProgressPoint[], key: "coverage" | "pace" | "fillerRate" | "pitchRange"): TrendPoint[] { // get the points of one line
  return points.flatMap((p) => { // go through all sessions
    const value = p[key]; // the number of this session
    return value === null ? [] : [{ id: p.sessionId, date: p.date, label: p.role, value }]; // leave it out if it is missing
  }); // end of the returned result
} // end of series function

/** Trends over the saved sessions. A chart needs at least two measured sessions. */
export default function ProgressSection({ points }: { points: ProgressPoint[] }) { // the "Your progress" part
  if (points.length === 0) return null; // show nothing without sessions
  const coverage = series(points, "coverage"); // points for covered key points
  const fillers = series(points, "fillerRate"); // points for filler words
  const pace = series(points, "pace"); // points for speaking speed
  const pitch = series(points, "pitchRange"); // points for voice movement

  return ( // return what to show on screen
    <section className="stack-md" aria-labelledby="progress-title">{/* the section */}
      <h2 id="progress-title">Your progress</h2>{/* its heading */}
      {![coverage, fillers, pace, pitch].some((s) => s.length >= 2) ? ( // is there no line with two points?
        <p className="muted">Finish one more interview to see how your results change.</p> // ask for one more interview
      ) : ( // otherwise show this
        <>{/* group of elements without an extra box */}
          <div className="trend-grid">{/* the charts side by side */}
            {coverage.length >= 2 && <TrendChart title="Key points covered" unit="%" points={coverage} max={100} />}{/* chart of covered key points */}
            {fillers.length >= 2 && <TrendChart title="Fillers per minute" unit="" points={fillers} />}{/* chart of filler words */}
            {pace.length >= 2 && ( // is there enough data for the speed?
              <TrendChart // the chart
                title="Speaking pace" // its title
                unit=" wpm" // its unit
                points={pace} // its points
                band={{ from: 120, to: 160, label: "Shaded: 120–160 wpm, a common comfortable range." }} // the normal range in colour
              /> // end of this TrendChart element
            )}{/* end of this optional part */}
            {pitch.length >= 2 && ( // is there enough data for voice movement?
              <TrendChart // the chart
                title="Pitch range" // its title
                unit=" semitones" // its unit
                points={pitch} // its points
                band={{ from: 3.5, to: 7, label: "Shaded: 3.5–7 semitones, typical when people speak freely." }} // the normal range in colour
              /> // end of this TrendChart element
            )}{/* end of this optional part */}
          </div>{/* end of the "trend-grid" part */}
          <details className="transcript">{/* a part that can be opened */}
            <summary>Show as a table</summary>{/* its title */}
            <div className="table-scroll">{/* lets wide tables scroll */}
              <table className="data-table">{/* the table with all numbers */}
                <thead>{/* the head of the table */}
                  <tr>{/* the head row */}
                    <th scope="col">Session</th>{/* column: session */}
                    <th scope="col">Key points</th>{/* column: key points */}
                    <th scope="col">Fillers per minute</th>{/* column: filler words */}
                    <th scope="col">Pace</th>{/* column: speed */}
                    <th scope="col">Pitch range</th>{/* column: voice movement */}
                  </tr>{/* end of this tr element */}
                </thead>{/* end of this thead element */}
                <tbody>{/* the body of the table */}
                  {points.map((p) => ( // one row for each session
                    <tr key={p.sessionId}>{/* the row */}
                      <th scope="row">{/* the name of the row */}
                        {dateFmt.format(new Date(p.date))}, {p.role}{/* date and job role */}
                      </th>{/* end of this th element */}
                      <td>{p.coverage === null ? "Not scored" : `${p.coverage}%`}</td>{/* covered key points */}
                      <td>{p.fillerRate ?? "Not measured"}</td>{/* filler words */}
                      <td>{p.pace === null ? "Not measured" : `${p.pace} wpm`}</td>{/* speed */}
                      <td>{p.pitchRange === null ? "Not measured" : `${p.pitchRange} semitones`}</td>{/* voice movement */}
                    </tr> // end of this tr element
                  ))}{/* end of this list */}
                </tbody>{/* end of this tbody element */}
              </table>{/* end of the "data-table" part */}
            </div>{/* end of the "table-scroll" part */}
          </details>{/* end of the "transcript" part */}
          <p className="muted small">{/* a short note */}
            Questions differ between sessions, so small changes are normal. Repeats of a single question are not included.{/* the text */}
          </p>{/* end of the "muted" part */}
        </> // end of the group of elements
      )}{/* end of this part */}
    </section> // end of the "stack-md" part
  ); // end of the returned result
} // end of ProgressSection function
