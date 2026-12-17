/** Live input level so the candidate can see the mic is picking them up. */
export default function MicLevelMeter({ level, active }: { level: number; active: boolean }) { // shows how loud the microphone is
  const bars = 12; // it has 12 bars
  const lit = active ? Math.round(level * bars) : 0; // how many bars are lit
  return ( // return what to show on screen
    <div className="mic-meter" aria-hidden="true">{/* the frame, hidden from screen readers */}
      {Array.from({ length: bars }, (_, i) => ( // make the bars
        <span key={i} className={`mic-meter__bar${i < lit ? " is-lit" : ""}`} style={{ height: `${30 + i * 6}%` }} /> // one bar; the bars get higher to the right
      ))}{/* end of this small function */}
    </div> // end of the "mic-meter" part
  ); // end of the returned result
} // end of MicLevelMeter function
