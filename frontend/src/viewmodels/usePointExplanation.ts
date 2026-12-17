import { useCallback, useEffect, useRef, useState } from "react";
import type { KeyPointScore, PointExplanation } from "../domain/types";
import { explainPoint } from "../services/explainApi";

/** ViewModel for "Why?" on one key point: loads the explanation on first use, then shows or hides it. */
export function usePointExplanation(point: KeyPointScore) {
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<PointExplanation | null>(null);
  const [error, setError] = useState<string | null>(null);
  const controller = useRef<AbortController | null>(null);

  useEffect(() => () => controller.current?.abort(), []);

  const toggle = useCallback(async () => {
    if (loading) return;
    if (open && !error) return setOpen(false);
    setOpen(true);
    setError(null);
    if (result) return;
    const c = new AbortController();
    controller.current = c;
    setLoading(true);
    try {
      const r = await explainPoint(point, c.signal);
      if (!c.signal.aborted) setResult(r);
    } catch (e) {
      if (!c.signal.aborted) setError(e instanceof Error ? e.message : "The explanation could not be made.");
    } finally {
      if (!c.signal.aborted) setLoading(false);
    }
  }, [loading, open, error, result, point]);

  return { open, loading, result, error, toggle };
}
