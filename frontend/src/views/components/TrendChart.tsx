import { useState, type KeyboardEvent, type PointerEvent } from "react"; // load useState, KeyboardEvent, PointerEvent from React, the screen-building library

export interface TrendPoint { // one point in a chart
  id: string; // the id of the session
  date: string; // its date
  label: string; // its name
  value: number; // the number
} // end of TrendPoint

interface Props { // the inputs this component accepts
  title: string; // the title
  unit: string; // the unit
  /** At least two, oldest first. */
  points: TrendPoint[]; // the points
  /** Top of the axis; by default a round number above the largest value. */
  max?: number; // the top of the scale
  /** A shaded reference range, with its description. */
  band?: { from: number; to: number; label: string }; // the normal range
} // end of Props

const W = 340; // the width of the drawing
const H = 170; // the height of the drawing
const PAD = { top: 14, right: 16, bottom: 28, left: 38 }; // empty space at the edges
const PLOT_W = W - PAD.left - PAD.right; // the width of the part with the line
const dateFmt = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" }); // how dates are written

/** An even number of round steps, so the middle grid line is also a round number. */
function niceMax(v: number): number { // choose a round number for the top of the scale
  const step = [1, 2, 5, 10, 20, 50, 100].find((s) => v <= s * 4) ?? 200; // the size of one step
  return Math.max(2, 2 * Math.ceil(v / (2 * step))) * step; // an even number of steps
} // end of niceMax function

/** One measure over the sessions, evenly spaced in order. Hover, tap or use the arrow keys for values. */
export default function TrendChart({ title, unit, points, max, band }: Props) { // draws a line chart
  const [active, setActive] = useState<number | null>(null); // the point the user points at
  const last = points.length - 1; // the number of the last point
  const top = max ?? niceMax(Math.max(...points.map((p) => p.value), band?.to ?? 0)); // the top of the scale
  const x = (i: number) => PAD.left + (i / last) * PLOT_W; // from point number to left-right position
  const y = (v: number) => H - PAD.bottom - (v / top) * (H - PAD.top - PAD.bottom); // from value to up-down position
  const shown = Math.min(active ?? last, last); // show the chosen point, or the last one
  const p = points[shown]; // the point itself
  const clamp = (i: number) => Math.min(last, Math.max(0, i)); // keep the number inside the list

  function onPoint(e: PointerEvent<SVGSVGElement>) { // when the mouse or finger moves
    const box = e.currentTarget.getBoundingClientRect(); // the place of the drawing on the screen
    const px = ((e.clientX - box.left) / box.width) * W; // the position inside the drawing
    setActive(clamp(Math.round(((px - PAD.left) / PLOT_W) * last))); // choose the nearest point
  } // end of onPoint function

  function onKey(e: KeyboardEvent) { // when a key is pressed
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return; // only the left and right arrow keys
    e.preventDefault(); // do not scroll the page
    setActive(clamp(shown + (e.key === "ArrowRight" ? 1 : -1))); // go one point further or back
  } // end of onKey function

  return ( // return what to show on screen
    <figure className="card trend">{/* the frame */}
      <figcaption>{/* the text above the chart */}
        <span className="trend__title">{title}</span>{/* the title */}
        <span className="trend__value" aria-live="polite">{/* the chosen value, also read by screen readers */}
          <strong>{/* in bold */}
            {p.value}{/* the number */}
            {unit}{/* the unit */}
          </strong>{" "}{/* end of bold, then a space */}
          <span className="muted small">{/* the small text beside it */}
            {active === null ? "Latest" : p.label}, {dateFmt.format(new Date(p.date))}{/* "Latest" or the name, and the date */}
          </span>{/* end of the "muted" part */}
        </span>{/* end of the "trend__value" part */}
      </figcaption>{/* end of this figcaption element */}
      <svg // a small drawing
        viewBox={`0 0 ${W} ${H}`} // the size of the drawing
        role="img" // tell screen readers it is a picture
        tabIndex={0} // it can be reached with the keyboard
        aria-label={`${title}: ${points[0].value}${unit} in the first session, ${points[last].value}${unit} in the latest of ${points.length}. Use the left and right arrow keys for each value.`} // describe it in words
        onPointerMove={onPoint} // when the pointer moves
        onPointerDown={onPoint} // when the user taps
        onPointerLeave={() => setActive(null)} // when the pointer leaves
        onKeyDown={onKey} // when a key is pressed
        onBlur={() => setActive(null)} // when the keyboard goes elsewhere
      >{/* end of this svg element */}
        {band && <rect className="trend__band" x={PAD.left} width={PLOT_W} y={y(band.to)} height={y(band.from) - y(band.to)} />}{/* the normal range as a coloured area */}
        {[0, top / 2, top].map((v) => ( // three help lines: bottom, middle and top
          <g key={v}>{/* one help line with its number */}
            <line className="trend__grid" x1={PAD.left} x2={W - PAD.right} y1={y(v)} y2={y(v)} />{/* the line */}
            <text className="trend__tick" x={PAD.left - 8} y={y(v) + 4} textAnchor="end">{/* the number beside it */}
              {v}{/* the number */}
            </text>{/* end of the "trend__tick" part */}
          </g> // end of this g element
        ))}{/* end of this list */}
        <text className="trend__tick" x={PAD.left} y={H - 6}>{/* the text at the left end */}
          {dateFmt.format(new Date(points[0].date))}{/* the first date */}
        </text>{/* end of the "trend__tick" part */}
        <text className="trend__tick" x={W - PAD.right} y={H - 6} textAnchor="end">{/* the text at the right end */}
          {dateFmt.format(new Date(points[last].date))}{/* the last date */}
        </text>{/* end of the "trend__tick" part */}
        {active !== null && <line className="trend__cursor" x1={x(shown)} x2={x(shown)} y1={PAD.top} y2={H - PAD.bottom} />}{/* a line at the chosen point */}
        <polyline className="trend__line" points={points.map((q, i) => `${x(i)},${y(q.value)}`).join(" ")} />{/* the line of the chart */}
        {points.map((q, i) => ( // go through the points
          <circle key={q.id} className="trend__dot" cx={x(i)} cy={y(q.value)} r={i === shown ? 6 : 4} /> // a dot; the chosen one is larger
        ))}{/* end of this list */}
      </svg>{/* end of this svg element */}
      {band && <p className="muted small trend__note">{band.label}</p>}{/* the text about the normal range */}
    </figure> // end of the "card" part
  ); // end of the returned result
} // end of TrendChart function
