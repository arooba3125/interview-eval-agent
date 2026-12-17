const W = 640; // the width of the drawing
const H = 130; // the height of the drawing
const PAD = { top: 10, right: 8, bottom: 22, left: 34 }; // empty space at the edges

interface Props { // the inputs this component accepts
  /** Semitones above or below the speaker's own middle pitch, evenly spaced; null = no voice. */
  values: (number | null)[]; // the pitch values
  startS: number; // start time in seconds
  endS: number; // end time in seconds
} // end of Props

const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`; // turn seconds into text like 1:05

/** How the pitch of one answer moved. Breaks in the line are pauses and unvoiced sounds. */
export default function PitchContour({ values, startS, endS }: Props) { // draws how the voice went up and down
  const heard = values.filter((v): v is number => v !== null); // only parts with voice
  if (heard.length < 2) return null; // too little to draw
  const top = Math.max(6, Math.ceil(Math.max(...heard.map(Math.abs)))); // the highest value on the scale, at least 6
  const x = (i: number) => PAD.left + (i / (values.length - 1)) * (W - PAD.left - PAD.right); // from place in the list to left-right position
  const y = (v: number) => PAD.top + ((top - v) / (2 * top)) * (H - PAD.top - PAD.bottom); // from pitch to up-down position

  const runs: string[][] = [[]]; // the lines; a pause starts a new one
  values.forEach((v, i) => { // go through the values
    if (v === null) runs.push([]); // a pause: start a new line
    else runs[runs.length - 1].push(`${x(i).toFixed(1)},${y(v).toFixed(1)}`); // otherwise add a point to the last line
  }); // end of this small function

  return ( // return what to show on screen
    <figure className="contour">{/* the frame */}
      <figcaption className="observation__note">Pitch over the answer, in semitones from your own middle pitch</figcaption>{/* the text above the drawing */}
      <svg // a small drawing
        viewBox={`0 0 ${W} ${H}`} // the size of the drawing
        role="img" // tell screen readers it is a picture
        aria-label={`Pitch moved between ${Math.min(...heard).toFixed(0)} and +${Math.max(...heard).toFixed(0)} semitones around your middle pitch.`} // describe it in words
      >{/* end of this svg element */}
        {[top, 0, -top].map((v) => ( // three help lines: top, middle and bottom
          <g key={v}>{/* one help line with its text */}
            <line className="trend__grid" x1={PAD.left} x2={W - PAD.right} y1={y(v)} y2={y(v)} />{/* the line */}
            <text className="trend__tick" x={PAD.left - 6} y={y(v) + 4} textAnchor="end">{/* the number beside it */}
              {v > 0 ? `+${v}` : v < 0 ? `−${-v}` : "0"}{/* with plus or minus sign */}
            </text>{/* end of the "trend__tick" part */}
          </g> // end of this g element
        ))}{/* end of this list */}
        <text className="trend__tick" x={PAD.left} y={H - 4}>{/* the text at the left end */}
          {clock(startS)}{/* the start time */}
        </text>{/* end of the "trend__tick" part */}
        <text className="trend__tick" x={W - PAD.right} y={H - 4} textAnchor="end">{/* the text at the right end */}
          {clock(endS)}{/* the end time */}
        </text>{/* end of the "trend__tick" part */}
        {runs // the lines of the voice
          .filter((r) => r.length > 0) // without empty ones
          .map((r) => ( // go through them
            // A single point is drawn as a short dash so it stays visible.
            <polyline key={r[0]} className="trend__line contour__line" points={r.length > 1 ? r.join(" ") : `${r[0]} ${r[0]}`} /> // draw one line
          ))}{/* end of this list */}
      </svg>{/* end of this svg element */}
    </figure> // end of the "contour" part
  ); // end of the returned result
} // end of PitchContour function
