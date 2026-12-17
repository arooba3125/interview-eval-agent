import { useCallback, useEffect, useRef, useState } from "react"; // load React tools for functions, effects, stored values and state
import type { KeyPointScore, PointExplanation } from "../domain/types"; // load the types KeyPointScore, PointExplanation from our own "types" file
import { explainPoint } from "../services/explainApi"; // load explainPoint from our own "explainApi" file

/** ViewModel for "Why?" on one key point: loads the explanation on first use, then shows or hides it. */
export function usePointExplanation(point: KeyPointScore) { // runs the "Why?" button of one key point
  const [open, setOpen] = useState(false); // is the explanation open?
  const [loading, setLoading] = useState(false); // is it loading?
  const [result, setResult] = useState<PointExplanation | null>(null); // the explanation
  const [error, setError] = useState<string | null>(null); // the error text
  const controller = useRef<AbortController | null>(null); // lets us stop the request

  useEffect(() => () => controller.current?.abort(), []); // stop the request when the page is left

  const toggle = useCallback(async () => { // when the button is pressed
    if (loading) return; // do nothing while loading
    if (open && !error) return setOpen(false); // close it if it is open
    setOpen(true); // open it
    setError(null); // remove the old error
    if (result) return; // it is already loaded
    const c = new AbortController(); // lets us stop this request
    controller.current = c; // remember it
    setLoading(true); // show that it is loading
    try { // try the steps below and catch any error
      const r = await explainPoint(point, c.signal); // ask the server
      if (!c.signal.aborted) setResult(r); // show the explanation
    } catch (e) { // if something went wrong
      if (!c.signal.aborted) setError(e instanceof Error ? e.message : "The explanation could not be made."); // show the error
    } finally { // always do this at the end
      if (!c.signal.aborted) setLoading(false); // loading is over
    } // end of the clean-up part
  }, [loading, open, error, result, point]); // end of toggle; re-created or re-run when loading, open, error, result, point changes

  return { open, loading, result, error, toggle }; // what the page can use
} // end of usePointExplanation function
