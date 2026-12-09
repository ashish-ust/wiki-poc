import { Link, Navigate, useParams, useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { api, unwrap } from "../api/client";

/** `[[Title]]` links point here; find the page by title (same space first) and redirect. */
export function ResolveLink() {
  const { title = "" } = useParams();
  const [params] = useSearchParams();
  const space = params.get("space");
  const lookup = useQuery({
    queryKey: ["resolve", title, space],
    queryFn: () =>
      unwrap(api.GET("/api/v1/pages/lookup", { params: { query: { q: title, limit: 50 } } })),
  });
  if (lookup.isLoading) return <div className="muted">Finding “{title}”…</div>;
  const exact = (lookup.data ?? []).filter((p) => p.title.toLowerCase() === title.toLowerCase());
  const hit = exact.find((p) => p.space_key === space) ?? exact[0];
  if (hit) return <Navigate to={`/pages/${hit.id}`} replace />;
  return (
    <div>
      <h1>“{title}” does not exist yet</h1>
      {space && (
        <Link to={`/spaces/${space}/new?title=${encodeURIComponent(title)}`}>
          <button type="button" className="primary">
            Create it in {space}
          </button>
        </Link>
      )}
    </div>
  );
}
