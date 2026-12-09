import { Link } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { api, unwrap } from "../api/client";
import { keys } from "../api/queries";
import { actorLabel, formatDate } from "../lib/format";

export function RecentList({ space, limit = 50 }: { space?: string; limit?: number }) {
  const recent = useQuery({
    queryKey: [...keys.recent(space), limit],
    queryFn: () =>
      unwrap(api.GET("/api/v1/recent", { params: { query: { space: space ?? null, limit } } })),
  });
  if (recent.error) return <div className="error">{recent.error.message}</div>;
  if (recent.data?.length === 0) return <p className="muted">Nothing yet.</p>;
  return (
    <ul style={{ listStyle: "none", padding: 0, margin: 0 }}>
      {(recent.data ?? []).map((p) => (
        <li key={p.id} style={{ padding: "6px 0", borderBottom: "1px solid var(--border)" }}>
          <Link to={`/pages/${p.id}`}>{p.title}</Link>
          <div className="muted" style={{ fontSize: 12 }}>
            {p.space_key} · v{p.version} · {actorLabel(p.updated_by)} · {formatDate(p.updated_at)}
          </div>
        </li>
      ))}
    </ul>
  );
}

export function RecentPage() {
  return (
    <div>
      <h1>Recent changes</h1>
      <RecentList />
    </div>
  );
}
