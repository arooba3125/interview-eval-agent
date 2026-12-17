const STEPS = ["Choose interview", "Check devices", "Interview", "Report"] as const; // the four steps of the app

/** Where the candidate is in the overall flow. */
export default function StepIndicator({ current }: { current: 0 | 1 | 2 | 3 }) { // shows which step the user is at
  return ( // return what to show on screen
    <ol className="steps" aria-label="Interview steps">{/* the list */}
      {STEPS.map((label, i) => { // go through the steps
        const state = i < current ? "done" : i === current ? "current" : "todo"; // done, now, or still to come
        return ( // return what to show on screen
          <li key={label} className={`steps__item steps__item--${state}`} aria-current={i === current ? "step" : undefined}>{/* one step */}
            <span className="steps__num" aria-hidden="true">{/* its number */}
              {i < current ? "✓" : i + 1}{/* a tick when it is done */}
            </span>{/* end of the "steps__num" part */}
            <span className="steps__label">{/* its name */}
              {label}{/* the text */}
              {state === "done" && <span className="visually-hidden"> (completed)</span>}{/* more text for screen readers */}
            </span>{/* end of the "steps__label" part */}
          </li> // end of this li element
        ); // end of the returned result
      })}{/* end of this list */}
    </ol> // end of the "steps" part
  ); // end of the returned result
} // end of StepIndicator function
