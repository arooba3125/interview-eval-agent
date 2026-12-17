import { useCallback, useMemo, useState } from "react"; // load useCallback, useMemo, useState from React, the screen-building library
import type { SessionRecord } from "../domain/types"; // load the type SessionRecord from our own "types" file
import { progressPoints } from "../domain/progress"; // load progressPoints from our own "progress" file
import { deliveryOverview } from "../domain/scoring"; // load deliveryOverview from our own "scoring" file
import { historyStore } from "../services/historyStore"; // load historyStore from our own "historyStore" file

export interface SessionListItem { // one row of the list
  record: SessionRecord; // the session
  /** Average measured speaking pace, or null when no answer could be measured. */
  averagePace: number | null; // average speaking speed
  answered: number; // how many are answered
  /** null: the interview had no fixed number of questions. */
  total: number | null; // how many questions there were
} // end of SessionListItem

/** ViewModel for the previous-sessions list. */
export function useSessionHistory() { // everything the history page needs
  const [records, setRecords] = useState<SessionRecord[]>(() => historyStore.list()); // all saved sessions
  const [roleFilter, setRoleFilter] = useState("all"); // the chosen job role; "all" shows every role

  const items: SessionListItem[] = useMemo( // the rows to show
    () => // calculated only when needed
      records // start with all sessions
        .filter((r) => roleFilter === "all" || r.session.job_role === roleFilter) // only the chosen role
        .map((r) => ({ // turn each into a row
          record: r, // the session
          averagePace: deliveryOverview(r.results).averagePace, // its average speed
          answered: r.results.length, // its number of answers
          total: r.results[0]?.question.total ?? null, // its number of questions
        })), // end of this list
    [records, roleFilter], // calculate again when these change
  ); // end of items

  const shown = useMemo(() => items.map((i) => i.record), [items]); // the sessions that are shown
  const progress = useMemo(() => progressPoints(shown), [shown]); // the points of the progress chart

  const roles = useMemo(() => Array.from(new Set(records.map((r) => r.session.job_role))).sort(), [records]); // all roles once, in alphabetical order

  const remove = useCallback((id: string) => { // delete a session
    historyStore.remove(id); // remove it from the storage
    setRecords(historyStore.list()); // read the list again
  }, []); // end of remove; set up only once

  return { items, shown, progress, roles, roleFilter, setRoleFilter, remove, totalCount: records.length }; // what the page can use
} // end of useSessionHistory function
