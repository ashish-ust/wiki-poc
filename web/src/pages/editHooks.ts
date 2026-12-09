import { useEffect, useRef, useState } from "react";
import { useLatest } from "../lib/useLatest";
import { api, unwrap, type Schemas } from "../api/client";

export const AUTOSAVE_MS = 5_000;
export const HEARTBEAT_MS = 20_000;

/** Soft edit lock: heartbeat while the editor is open, release on leave. */
export function useEditLock(pageId: string): Schemas["LockStatus"] | null {
  const [lock, setLock] = useState<Schemas["LockStatus"] | null>(null);
  useEffect(() => {
    let alive = true;
    const beat = () =>
      unwrap(api.POST("/api/v1/pages/{page_id}/lock", { params: { path: { page_id: pageId } } }))
        .then((status) => alive && setLock(status))
        .catch(() => undefined);
    void beat();
    const timer = window.setInterval(() => void beat(), HEARTBEAT_MS);
    return () => {
      alive = false;
      window.clearInterval(timer);
      void unwrap(
        api.DELETE("/api/v1/pages/{page_id}/lock", { params: { path: { page_id: pageId } } }),
      ).catch(() => undefined);
    };
  }, [pageId]);
  return lock;
}

export interface DraftState {
  title: string;
  markdown: string;
  baseVersion: number;
}

/** Saves the draft every 5 s while there are unsaved changes. Returns the last save time. */
export function useAutosave(pageId: string, state: DraftState, dirty: boolean, enabled = true) {
  const [savedAt, setSavedAt] = useState<Date | null>(null);
  const [error, setError] = useState<string | null>(null);
  const latest = useLatest(state);
  const dirtyRef = useLatest(dirty);
  const lastSaved = useRef<string>("");

  useEffect(() => {
    if (!enabled) return;
    const timer = window.setInterval(() => {
      const s = latest.current;
      const fingerprint = `${s.title}\u0000${s.markdown}`;
      if (!dirtyRef.current || fingerprint === lastSaved.current) return;
      lastSaved.current = fingerprint;
      unwrap(
        api.PUT("/api/v1/pages/{page_id}/draft", {
          params: { path: { page_id: pageId } },
          body: { title: s.title, markdown: s.markdown, base_version: s.baseVersion, message: "" },
        }),
      )
        .then(() => {
          setSavedAt(new Date());
          setError(null);
        })
        .catch((e: unknown) => {
          lastSaved.current = "";
          setError(e instanceof Error ? e.message : "Draft save failed");
        });
    }, AUTOSAVE_MS);
    return () => window.clearInterval(timer);
  }, [enabled, pageId, latest, dirtyRef]);

  return { savedAt, error };
}
