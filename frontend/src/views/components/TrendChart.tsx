import { useState, type KeyboardEvent, type PointerEvent } from "react";

export interface TrendPoint {
  id: string;
  date: string;
  label: string;
  value: number;
}

interface Props {
  title: string;
  unit: string;
  /** At least two, oldest first. */
  points: TrendPoint[];
  /** Top of the axis; by default a round number above the largest value. */
  max?: number;
  /** A shaded reference range, with its description. */
  band?: { from: number; to: number; label: string };
}

const W = 340;
const H = 170;
const PAD = { top: 14, right: 16, bottom: 28, left: 38 };
const PLOT_W = W - PAD.left - PAD.right;
const dateFmt = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" });

/** An even number of round steps, so the middle grid line is also a round number. */
function niceMax(v: number): number {
  const step = [1, 2, 5, 10, 20, 50, 100].find((s) => v <= s * 4) ?? 200;
  return Math.max(2, 2 * Math.ceil(v / (2 * step))) * step;
}

/** One measure over the sessions, evenly spaced in order. Hover, tap or use the arrow keys for values. */
export default function TrendChart({ title, unit, points, max, band }: Props) {
  const [active, setActive] = useState<number | null>(null);
  const last = points.length - 1;
  const top = max ?? niceMax(Math.max(...points.map((p) => p.value), band?.to ?? 0));
  const x = (i: number) => PAD.left + (i / last) * PLOT_W;
  const y = (v: number) => H - PAD.bottom - (v / top) * (H - PAD.top - PAD.bottom);
  const shown = Math.min(active ?? last, last);
  const p = points[shown];
  const clamp = (i: number) => Math.min(last, Math.max(0, i));

  function onPoint(e: PointerEvent<SVGSVGElement>) {
    const box = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - box.left) / box.width) * W;
    setActive(clamp(Math.round(((px - PAD.left) / PLOT_W) * last)));
  }

  function onKey(e: KeyboardEvent) {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    setActive(clamp(shown + (e.key === "ArrowRight" ? 1 : -1)));
  }

  return (
    <figure className="card trend">
      <figcaption>
        <span className="trend__title">{title}</span>
        <span className="trend__value" aria-live="polite">
          <strong>
            {p.value}
            {unit}
          </strong>{" "}
          <span className="muted small">
            {active === null ? "Latest" : p.label}, {dateFmt.format(new Date(p.date))}
          </span>
        </span>
      </figcaption>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        tabIndex={0}
        aria-label={`${title}: ${points[0].value}${unit} in the first session, ${points[last].value}${unit} in the latest of ${points.length}. Use the left and right arrow keys for each value.`}
        onPointerMove={onPoint}
        onPointerDown={onPoint}
        onPointerLeave={() => setActive(null)}
        onKeyDown={onKey}
        onBlur={() => setActive(null)}
      >
        {band && <rect className="trend__band" x={PAD.left} width={PLOT_W} y={y(band.to)} height={y(band.from) - y(band.to)} />}
        {[0, top / 2, top].map((v) => (
          <g key={v}>
            <line className="trend__grid" x1={PAD.left} x2={W - PAD.right} y1={y(v)} y2={y(v)} />
            <text className="trend__tick" x={PAD.left - 8} y={y(v) + 4} textAnchor="end">
              {v}
            </text>
          </g>
        ))}
        <text className="trend__tick" x={PAD.left} y={H - 6}>
          {dateFmt.format(new Date(points[0].date))}
        </text>
        <text className="trend__tick" x={W - PAD.right} y={H - 6} textAnchor="end">
          {dateFmt.format(new Date(points[last].date))}
        </text>
        {active !== null && <line className="trend__cursor" x1={x(shown)} x2={x(shown)} y1={PAD.top} y2={H - PAD.bottom} />}
        <polyline className="trend__line" points={points.map((q, i) => `${x(i)},${y(q.value)}`).join(" ")} />
        {points.map((q, i) => (
          <circle key={q.id} className="trend__dot" cx={x(i)} cy={y(q.value)} r={i === shown ? 6 : 4} />
        ))}
      </svg>
      {band && <p className="muted small trend__note">{band.label}</p>}
    </figure>
  );
}
