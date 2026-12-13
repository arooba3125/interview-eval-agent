import { useCallback, useState } from "react";
import type { Question, SessionRecord } from "../domain/types";
import { historyStore } from "../services/historyStore";
import { interviewApi } from "../services/interviewApi";

/** ViewModel for answering one question of a report again, with the same camera and consent choices. */
export function useRetryQuestion() {
  const [error, setError] = useState<string | null>(null);

  const retry = useCallback(async (record: SessionRecord, question: Question): Promise<string | null> => {
    if (!interviewApi.createRetry) return null;
    setError(null);
    try {
      const session = await interviewApi.createRetry(record.session, question);
      historyStore.save({
        session,
        camera_enabled: record.camera_enabled,
        started_at: new Date().toISOString(),
        completed_at: null,
        results: [],
      });
      return session.id;
    } catch (e) {
      setError(e instanceof Error ? e.message : "The question could not be opened again.");
      return null;
    }
  }, []);

  return { canRetry: !!interviewApi.createRetry, retry, error };
}
