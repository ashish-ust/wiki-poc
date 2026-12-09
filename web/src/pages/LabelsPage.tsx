import { Link, useParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { api, unwrap } from "../api/client";
import { formatDate } from "../lib/format";

export function LabelsPage() {
  const labels = useQuery({
    queryKey: ["labels"],
    queryFn: () => unwrap(api.GET("/api/v1/labels")),
  });
  return (
    <div>
      <h1>Labels</h1>
      {labels.data?.length === 0 && <p className="muted">No labels yet. Add them from any page.</p>}
      <div className="row">
        {(labels.data ?? []).map((l) => (
          <Link
            key={l.label}
            to={`/labels/${encodeURIComponent(l.label)}`}
            style={{ fontSize: 14 + Math.min(l.count, 10) }}
          >
            {l.label} <span className="muted">({l.count})</span>
          </Link>
        ))}
      </div>
    </div>
  );
}

export function LabelPages() {
  const { label = "" } = useParams();
  const pages = useQuery({
    queryKey: ["label", label],
    queryFn: () => unwrap(api.GET("/api/v1/labels/{label}/pages", { params: { path: { label } } })),
  });
  return (
    <div>
      <Link to="/labels">← All labels</Link>
      <h1>Pages labelled “{label}”</h1>
      <ul>
        {(pages.data ?? []).map((p) => (
          <li key={p.id}>
            <Link to={`/pages/${p.id}`}>{p.title}</Link>{" "}
            <span className="muted">
              · {p.space_key} · {formatDate(p.updated_at)}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
