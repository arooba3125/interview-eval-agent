import { useCallback, useMemo, useState } from "react";
import type { SessionRecord } from "../domain/types";
import { progressPoints } from "../domain/progress";
import { deliveryOverview } from "../domain/scoring";
import { historyStore } from "../services/historyStore";

export interface SessionListItem {
  record: SessionRecord;
  /** Average measured speaking pace, or null when no answer could be measured. */
  averagePace: number | null;
  answered: number;
  /** null: the interview had no fixed number of questions. */
  total: number | null;
}

/** ViewModel for the previous-sessions list. */
export function useSessionHistory() {
  const [records, setRecords] = useState<SessionRecord[]>(() => historyStore.list());
  const [roleFilter, setRoleFilter] = useState("all");

  const items: SessionListItem[] = useMemo(
    () =>
      records
        .filter((r) => roleFilter === "all" || r.session.job_role === roleFilter)
        .map((r) => ({
          record: r,
          averagePace: deliveryOverview(r.results).averagePace,
          answered: r.results.length,
          total: r.results[0]?.question.total ?? null,
        })),
    [records, roleFilter],
  );

  const shown = useMemo(() => items.map((i) => i.record), [items]);
  const progress = useMemo(() => progressPoints(shown), [shown]);

  const roles = useMemo(() => Array.from(new Set(records.map((r) => r.session.job_role))).sort(), [records]);

  const remove = useCallback((id: string) => {
    historyStore.remove(id);
    setRecords(historyStore.list());
  }, []);

  return { items, shown, progress, roles, roleFilter, setRoleFilter, remove, totalCount: records.length };
}
