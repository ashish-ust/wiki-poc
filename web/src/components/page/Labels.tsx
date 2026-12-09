import { useState, type SyntheticEvent } from "react";
import { Link } from "react-router";
import { useMutation } from "@tanstack/react-query";
import { api, unwrap } from "../../api/client";
import { useInvalidatePage } from "../../api/queries";
import styles from "./Panels.module.css";

export function normalizeLabel(raw: string): string {
  return raw.trim().toLowerCase().replace(/\s+/g, "-");
}

export function Labels({
  pageId,
  labels,
  canEdit,
}: {
  pageId: string;
  labels: string[];
  canEdit: boolean;
}) {
  const [value, setValue] = useState("");
  const invalidate = useInvalidatePage();
  const save = useMutation({
    mutationFn: (next: string[]) =>
      unwrap(
        api.PUT("/api/v1/pages/{page_id}/labels", {
          params: { path: { page_id: pageId } },
          body: { labels: next },
        }),
      ),
    onSettled: () => {
      invalidate(pageId);
    },
  });
  const add = (e: SyntheticEvent) => {
    e.preventDefault();
    const label = normalizeLabel(value);
    if (label && !labels.includes(label)) save.mutate([...labels, label]);
    setValue("");
  };
  return (
    <div className={styles.labels} aria-label="Labels">
      {labels.map((l) => (
        <span key={l} className={styles.label}>
          <Link to={`/labels/${encodeURIComponent(l)}`}>{l}</Link>
          {canEdit && (
            <button
              type="button"
              aria-label={`Remove label ${l}`}
              onClick={() => save.mutate(labels.filter((x) => x !== l))}
            >
              ×
            </button>
          )}
        </span>
      ))}
      {canEdit && (
        <form onSubmit={add}>
          <input
            aria-label="Add label"
            placeholder="+ label"
            value={value}
            onChange={(e) => setValue(e.target.value)}
            className={styles.labelInput}
          />
        </form>
      )}
      {save.error && <span className="error">{save.error.message}</span>}
    </div>
  );
}
