import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, API_BASE, unwrap } from "../api/client";
import { usePage, useInvalidatePage } from "../api/queries";
import { downloadFile } from "../api/upload";
import { Viewer } from "../editor/Viewer";
import { Breadcrumbs } from "../components/Breadcrumbs";
import { Labels } from "../components/page/Labels";
import { Attachments } from "../components/page/Attachments";
import { Comments } from "../components/page/Comments";
import { Backlinks } from "../components/page/Backlinks";
import { actorLabel, formatDate } from "../lib/format";
import styles from "./PageView.module.css";

export function PageView() {
  const { id = "" } = useParams();
  const [params] = useSearchParams();
  const version = params.get("version") ? Number(params.get("version")) : undefined;
  const page = usePage(id, version);
  const navigate = useNavigate();
  const invalidate = useInvalidatePage();
  const [anchor, setAnchor] = useState<string | null>(null);
  const [selection, setSelection] = useState<string | null>(null);
  const drafts = useQuery({
    queryKey: ["drafts", id],
    enabled: Boolean(page.data?.can_edit),
    queryFn: () =>
      unwrap(api.GET("/api/v1/pages/{page_id}/drafts", { params: { path: { page_id: id } } })),
  });
  const remove = useMutation({
    mutationFn: () =>
      unwrap(api.DELETE("/api/v1/pages/{page_id}", { params: { path: { page_id: id } } })),
    onSuccess: () => {
      const key = page.data?.space_key ?? "";
      invalidate(id, key);
      void navigate(`/spaces/${key}`);
    },
  });

  if (page.isLoading) return <div className="muted">Loading…</div>;
  if (page.error || !page.data)
    return <div className="error">{page.error?.message ?? "Page not found"}</div>;
  const p = page.data;
  const old = p.viewing_version !== p.version;
  const otherDrafts = (drafts.data ?? []).filter((d) => d.owner.startsWith("agent:"));

  const captureSelection = () => {
    const text = window.getSelection()?.toString().trim() ?? "";
    setSelection(text && text.length <= 300 ? text : null);
  };

  return (
    <article className={styles.page}>
      <Breadcrumbs spaceKey={p.space_key} crumbs={p.breadcrumbs.filter((c) => c.id !== p.id)} />
      {old && (
        <div className={styles.banner}>
          You are viewing version {p.viewing_version} of {p.version}.{" "}
          <Link to={`/pages/${p.id}`}>View current</Link>
          {" · "}
          <Link to={`/pages/${p.id}/history`}>History</Link>
        </div>
      )}
      {otherDrafts.length > 0 && !old && (
        <div className={styles.banner}>
          {otherDrafts.length} agent edit{otherDrafts.length > 1 ? "s" : ""} waiting for review.{" "}
          <Link to={`/pages/${p.id}/drafts`}>Review</Link>
        </div>
      )}
      <header className={styles.header}>
        <h1 className={styles.title}>{p.title}</h1>
        <div className={styles.actions} data-print="hide">
          {p.can_edit && !old && (
            <Link to={`/pages/${p.id}/edit`}>
              <button type="button" className="primary">
                Edit
              </button>
            </Link>
          )}
          <Link to={`/pages/${p.id}/history`}>
            <button type="button">History</button>
          </Link>
          <button
            type="button"
            onClick={() => void downloadFile(`${API_BASE}/pages/${p.id}/export`, `${p.title}.zip`)}
          >
            Export
          </button>
          <button type="button" onClick={() => window.print()}>
            PDF
          </button>
          {p.can_edit && !old && (
            <button
              type="button"
              className="danger"
              onClick={() =>
                window.confirm(`Delete "${p.title}"? Pages with children cannot be deleted.`) &&
                remove.mutate()
              }
            >
              Delete
            </button>
          )}
        </div>
      </header>
      <div className={styles.meta}>
        v{p.viewing_version} · updated {formatDate(p.updated_at)} by {actorLabel(p.updated_by)}
      </div>
      <Labels pageId={p.id} labels={p.labels} canEdit={p.can_edit && !old} />
      {remove.error && <div className="error">{remove.error.message}</div>}
      <div className={styles.content} onMouseUp={captureSelection}>
        <Viewer markdown={p.markdown} pageId={p.id} spaceKey={p.space_key} />
        {selection && (
          <button
            type="button"
            className={styles.commentOnSelection}
            data-print="hide"
            onMouseDown={(e) => e.preventDefault()}
            onClick={() => {
              setAnchor(selection);
              setSelection(null);
              document.getElementById("comments")?.scrollIntoView({ behavior: "smooth" });
            }}
          >
            💬 Comment on selection
          </button>
        )}
      </div>
      <div data-print="hide">
        <Attachments pageId={p.id} canEdit={p.can_edit} />
        <Backlinks pageId={p.id} />
        <div id="comments">
          <Comments pageId={p.id} anchor={anchor} onAnchorUsed={() => setAnchor(null)} />
        </div>
      </div>
    </article>
  );
}
