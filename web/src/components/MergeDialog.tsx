import { useState } from "react";
import { Modal } from "./Modal";
import { DiffView } from "./DiffView";

export interface ConflictInfo {
  baseVersion: number;
  currentVersion: number;
  currentMarkdown: string;
  yourMarkdown: string;
}

/** Read the 409 details the API returns for a stale base_version. */
export function conflictFrom(
  details: Record<string, unknown>,
  fallbackMine: string,
): ConflictInfo | null {
  const current = details.current_version;
  if (typeof current !== "number") return null;
  return {
    baseVersion: typeof details.base_version === "number" ? details.base_version : 0,
    currentVersion: current,
    currentMarkdown: typeof details.current_markdown === "string" ? details.current_markdown : "",
    yourMarkdown: typeof details.your_markdown === "string" ? details.your_markdown : fallbackMine,
  };
}

interface Props {
  conflict: ConflictInfo;
  onResolve: (markdown: string, baseVersion: number) => void;
  onCancel: () => void;
}

/** Someone published while you were editing: compare, then keep theirs, keep yours, or merge by hand. */
export function MergeDialog({ conflict, onResolve, onCancel }: Props) {
  const [merged, setMerged] = useState(conflict.yourMarkdown);
  return (
    <Modal title="This page changed while you were editing" onClose={onCancel} wide>
      <p>
        You started from version {conflict.baseVersion}; version {conflict.currentVersion} is now
        published. Review the differences, then choose what to publish.
      </p>
      <DiffView
        before={conflict.currentMarkdown}
        after={conflict.yourMarkdown}
        leftLabel={`Published (v${String(conflict.currentVersion)})`}
        rightLabel="Your changes"
      />
      <h3>Merged result</h3>
      <textarea
        aria-label="Merged Markdown"
        value={merged}
        onChange={(e) => setMerged(e.target.value)}
        rows={12}
        style={{ width: "100%", fontFamily: "var(--font-mono)" }}
      />
      <div className="row" style={{ marginTop: 12 }}>
        <button type="button" onClick={() => setMerged(conflict.currentMarkdown)}>
          Start from published
        </button>
        <button type="button" onClick={() => setMerged(conflict.yourMarkdown)}>
          Start from mine
        </button>
        <span style={{ flex: 1 }} />
        <button type="button" onClick={onCancel}>
          Cancel
        </button>
        <button
          type="button"
          className="primary"
          onClick={() => onResolve(merged, conflict.currentVersion)}
        >
          Publish merged
        </button>
      </div>
    </Modal>
  );
}
