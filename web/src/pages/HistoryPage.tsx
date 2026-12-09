import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, unwrap } from "../api/client";
import { usePage, useVersions, useInvalidatePage } from "../api/queries";
import { DiffView } from "../components/DiffView";
import { actorLabel, formatDate } from "../lib/format";

function useVersion(pageId: string, version: number | null) {
  return useQuery({
    queryKey: ["version", pageId, version],
    enabled: version !== null,
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/pages/{page_id}/versions/{version}", {
          params: { path: { page_id: pageId, version: version ?? 0 } },
        }),
      ),
  });
}

export function HistoryPage() {
  const { id = "" } = useParams();
  const page = usePage(id);
  const versions = useVersions(id);
  const navigate = useNavigate();
  const invalidate = useInvalidatePage();
  const [picked, setPicked] = useState<number[]>([]);
  const [left, right] = [...picked].sort((a, b) => a - b);
  const a = useVersion(id, left ?? null);
  const b = useVersion(id, right ?? null);

  const restore = useMutation({
    mutationFn: (version: number) =>
      unwrap(
        api.POST("/api/v1/pages/{page_id}/versions/{version}/restore", {
          params: { path: { page_id: id, version } },
          body: { message: `Restored version ${String(version)}` },
        }),
      ),
    onSuccess: () => {
      invalidate(id, page.data?.space_key);
      void navigate(`/pages/${id}`);
    },
  });

  const toggle = (v: number) =>
    setPicked((p) => (p.includes(v) ? p.filter((x) => x !== v) : [...p, v].slice(-2)));

  return (
    <div className="stack">
      <div>
        <Link to={`/pages/${id}`}>← {page.data?.title ?? "Back"}</Link>
        <h1 style={{ margin: "8px 0" }}>Page history</h1>
        <p className="muted">Tick any two versions to compare them.</p>
      </div>
      {restore.error && <div className="error">{restore.error.message}</div>}
      <table className="grid">
        <thead>
          <tr>
            <th>Compare</th>
            <th>Version</th>
            <th>Title</th>
            <th>Author</th>
            <th>When</th>
            <th>Message</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {(versions.data ?? []).map((v) => (
            <tr key={v.version}>
              <td>
                <input
                  type="checkbox"
                  aria-label={`Compare version ${String(v.version)}`}
                  checked={picked.includes(v.version)}
                  onChange={() => toggle(v.version)}
                />
              </td>
              <td>
                <Link to={`/pages/${id}?version=${String(v.version)}`}>v{v.version}</Link>
                {v.version === page.data?.version && <strong> (current)</strong>}
              </td>
              <td>{v.title}</td>
              <td>{actorLabel(v.author)}</td>
              <td>{formatDate(v.created_at)}</td>
              <td>
                {v.message}
                {v.restored_from !== null && (
                  <span className="muted"> (restored from v{v.restored_from})</span>
                )}
              </td>
              <td>
                {page.data?.can_edit && v.version !== page.data.version && (
                  <button
                    type="button"
                    disabled={restore.isPending}
                    onClick={() =>
                      window.confirm(`Restore version ${String(v.version)}?`) &&
                      restore.mutate(v.version)
                    }
                  >
                    Restore
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {a.data && b.data && (
        <DiffView
          before={`# ${a.data.title}\n\n${a.data.markdown}`}
          after={`# ${b.data.title}\n\n${b.data.markdown}`}
          leftLabel={`v${String(a.data.version)} · ${formatDate(a.data.created_at)}`}
          rightLabel={`v${String(b.data.version)} · ${formatDate(b.data.created_at)}`}
        />
      )}
    </div>
  );
}
