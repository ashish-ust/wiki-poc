import { Link, useParams } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "../api/client";
import { keys, usePage, useInvalidatePage } from "../api/queries";
import { DiffView } from "../components/DiffView";
import { actorLabel, formatDate } from "../lib/format";

/** Review agent (and other) drafts: compare with the live page, approve or reject. */
export function DraftsPage() {
  const { id = "" } = useParams();
  const page = usePage(id);
  const client = useQueryClient();
  const invalidate = useInvalidatePage();
  const drafts = useQuery({
    queryKey: keys.drafts(id),
    queryFn: () =>
      unwrap(api.GET("/api/v1/pages/{page_id}/drafts", { params: { path: { page_id: id } } })),
  });
  const approve = useMutation({
    mutationFn: (owner: string) =>
      unwrap(
        api.POST("/api/v1/pages/{page_id}/publish", {
          params: { path: { page_id: id } },
          body: { owner, message: `Approved edit by ${owner}` },
        }),
      ),
    onSuccess: () => invalidate(id, page.data?.space_key),
  });
  const reject = useMutation({
    mutationFn: (owner: string) =>
      unwrap(
        api.DELETE("/api/v1/pages/{page_id}/draft", {
          params: { path: { page_id: id }, query: { owner } },
        }),
      ),
    onSettled: () => client.invalidateQueries({ queryKey: keys.drafts(id) }),
  });

  return (
    <div className="stack">
      <div>
        <Link to={`/pages/${id}`}>← {page.data?.title ?? "Back"}</Link>
        <h1 style={{ margin: "8px 0" }}>Drafts awaiting review</h1>
      </div>
      {(approve.error ?? reject.error) && (
        <div className="error">{(approve.error ?? reject.error)?.message}</div>
      )}
      {drafts.data?.length === 0 && <p className="muted">No drafts.</p>}
      {(drafts.data ?? []).map((d) => (
        <section
          key={d.owner}
          className="stack"
          style={{ borderTop: "1px solid var(--border)", paddingTop: 12 }}
        >
          <div className="row">
            <strong>{actorLabel(d.owner)}</strong>
            <span className="muted">
              based on v{d.base_version} · {formatDate(d.updated_at)}{" "}
              {d.message && `· ${d.message}`}
            </span>
            <span style={{ flex: 1 }} />
            <button type="button" onClick={() => reject.mutate(d.owner)}>
              Reject
            </button>
            <button
              type="button"
              className="primary"
              onClick={() => approve.mutate(d.owner)}
              disabled={approve.isPending}
            >
              Approve &amp; publish
            </button>
          </div>
          <DiffView
            before={`# ${page.data?.title ?? ""}\n\n${page.data?.markdown ?? ""}`}
            after={`# ${d.title}\n\n${d.markdown}`}
            leftLabel={`Published v${String(page.data?.version ?? "")}`}
            rightLabel="Draft"
          />
        </section>
      ))}
    </div>
  );
}
