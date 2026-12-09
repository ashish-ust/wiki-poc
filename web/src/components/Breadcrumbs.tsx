import { Link } from "react-router";
import type { Schemas } from "../api/client";

export function Breadcrumbs({
  spaceKey,
  crumbs,
}: {
  spaceKey: string;
  crumbs: Schemas["Crumb"][];
}) {
  return (
    <nav
      aria-label="Breadcrumbs"
      className="muted"
      style={{ fontSize: 13, marginBottom: 8 }}
      data-print="hide"
    >
      <Link to={`/spaces/${spaceKey}`}>{spaceKey}</Link>
      {crumbs.map((c) => (
        <span key={c.id}>
          {" / "}
          <Link to={`/pages/${c.id}`}>{c.title}</Link>
        </span>
      ))}
    </nav>
  );
}
