import { useState, type SyntheticEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "../../api/client";
import { keys, useComments } from "../../api/queries";
import { formatDate } from "../../lib/format";
import { findAndSelect } from "../../lib/findText";
import styles from "./Panels.module.css";

interface Props {
  pageId: string;
  anchor: string | null;
  onAnchorUsed: () => void;
}

/** Page and inline (anchored to selected text) comments, with resolve/reopen. */
export function Comments({ pageId, anchor, onAnchorUsed }: Props) {
  const comments = useComments(pageId);
  const client = useQueryClient();
  const [text, setText] = useState("");
  const [showResolved, setShowResolved] = useState(false);
  const refresh = () => client.invalidateQueries({ queryKey: keys.comments(pageId) });

  const add = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/v1/pages/{page_id}/comments", {
          params: { path: { page_id: pageId } },
          body: { text, anchor_text: anchor },
        }),
      ),
    onSuccess: () => {
      setText("");
      onAnchorUsed();
    },
    onSettled: refresh,
  });
  const resolve = useMutation({
    mutationFn: (v: { id: string; resolved: boolean }) =>
      unwrap(
        api.PATCH("/api/v1/pages/{page_id}/comments/{comment_id}", {
          params: { path: { page_id: pageId, comment_id: v.id } },
          body: { resolved: v.resolved },
        }),
      ),
    onSettled: refresh,
  });
  const remove = useMutation({
    mutationFn: (id: string) =>
      unwrap(
        api.DELETE("/api/v1/pages/{page_id}/comments/{comment_id}", {
          params: { path: { page_id: pageId, comment_id: id } },
        }),
      ),
    onSettled: refresh,
  });

  const submit = (e: SyntheticEvent) => {
    e.preventDefault();
    if (text.trim()) add.mutate();
  };
  const all = comments.data ?? [];
  const visible = all.filter((c) => showResolved || !c.resolved);
  const resolvedCount = all.length - all.filter((c) => !c.resolved).length;

  return (
    <section className={styles.panel} aria-label="Comments">
      <h3>Comments</h3>
      {resolvedCount > 0 && (
        <label className="row muted">
          <input
            type="checkbox"
            checked={showResolved}
            onChange={(e) => setShowResolved(e.target.checked)}
          />
          Show {resolvedCount} resolved
        </label>
      )}
      <ul className={styles.comments}>
        {visible.map((c) => (
          <li key={c.id} className={c.resolved ? styles.resolved : undefined}>
            <div className={styles.commentHead}>
              <strong>{c.author_name || c.author}</strong>
              <span className="muted">{formatDate(c.created_at)}</span>
            </div>
            {c.anchor_text && (
              <button
                type="button"
                className={styles.quote}
                onClick={() => findAndSelect(c.anchor_text ?? "")}
              >
                “{c.anchor_text}”
              </button>
            )}
            <div className={styles.commentText}>{c.text}</div>
            <div className="row">
              <button
                type="button"
                className="link"
                onClick={() => resolve.mutate({ id: c.id, resolved: !c.resolved })}
              >
                {c.resolved ? "Reopen" : "Resolve"}
              </button>
              <button
                type="button"
                className="link danger"
                onClick={() => window.confirm("Delete comment?") && remove.mutate(c.id)}
              >
                Delete
              </button>
            </div>
          </li>
        ))}
      </ul>
      <form onSubmit={submit} className="stack">
        {anchor && (
          <div className={styles.quote}>
            On “{anchor}”{" "}
            <button type="button" className="link" onClick={onAnchorUsed}>
              ✕
            </button>
          </div>
        )}
        <textarea
          aria-label="New comment"
          placeholder={anchor ? "Comment on the selected text" : "Add a comment"}
          value={text}
          rows={3}
          onChange={(e) => setText(e.target.value)}
        />
        <button type="submit" disabled={!text.trim() || add.isPending}>
          Comment
        </button>
        {add.error && <div className="error">{add.error.message}</div>}
      </form>
    </section>
  );
}
