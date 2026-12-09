import { Navigate, useParams } from "react-router";
import { useSpace } from "../api/queries";

/** /spaces/KEY → the space's home page. */
export function SpaceHome() {
  const { key = "" } = useParams();
  const space = useSpace(key);
  if (space.isLoading) return <div className="muted">Loading…</div>;
  if (space.error || !space.data)
    return <div className="error">{space.error?.message ?? "Space not found"}</div>;
  if (space.data.home_page_id) return <Navigate to={`/pages/${space.data.home_page_id}`} replace />;
  return (
    <div>
      <h1>{space.data.name}</h1>
      <p>{space.data.description}</p>
    </div>
  );
}
