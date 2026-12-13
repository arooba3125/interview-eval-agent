const W = 640;
const H = 130;
const PAD = { top: 10, right: 8, bottom: 22, left: 34 };

interface Props {
  /** Semitones above or below the speaker's own middle pitch, evenly spaced; null = no voice. */
  values: (number | null)[];
  startS: number;
  endS: number;
}

const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

/** How the pitch of one answer moved. Breaks in the line are pauses and unvoiced sounds. */
export default function PitchContour({ values, startS, endS }: Props) {
  const heard = values.filter((v): v is number => v !== null);
  if (heard.length < 2) return null;
  const top = Math.max(6, Math.ceil(Math.max(...heard.map(Math.abs))));
  const x = (i: number) => PAD.left + (i / (values.length - 1)) * (W - PAD.left - PAD.right);
  const y = (v: number) => PAD.top + ((top - v) / (2 * top)) * (H - PAD.top - PAD.bottom);

  const runs: string[][] = [[]];
  values.forEach((v, i) => {
    if (v === null) runs.push([]);
    else runs[runs.length - 1].push(`${x(i).toFixed(1)},${y(v).toFixed(1)}`);
  });

  return (
    <figure className="contour">
      <figcaption className="observation__note">Pitch over the answer, in semitones from your own middle pitch</figcaption>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label={`Pitch moved between ${Math.min(...heard).toFixed(0)} and +${Math.max(...heard).toFixed(0)} semitones around your middle pitch.`}
      >
        {[top, 0, -top].map((v) => (
          <g key={v}>
            <line className="trend__grid" x1={PAD.left} x2={W - PAD.right} y1={y(v)} y2={y(v)} />
            <text className="trend__tick" x={PAD.left - 6} y={y(v) + 4} textAnchor="end">
              {v > 0 ? `+${v}` : v < 0 ? `−${-v}` : "0"}
            </text>
          </g>
        ))}
        <text className="trend__tick" x={PAD.left} y={H - 4}>
          {clock(startS)}
        </text>
        <text className="trend__tick" x={W - PAD.right} y={H - 4} textAnchor="end">
          {clock(endS)}
        </text>
        {runs
          .filter((r) => r.length > 0)
          .map((r) => (
            // A single point is drawn as a short dash so it stays visible.
            <polyline key={r[0]} className="trend__line contour__line" points={r.length > 1 ? r.join(" ") : `${r[0]} ${r[0]}`} />
          ))}
      </svg>
    </figure>
  );
}
