import { Link } from "react-router";
import { useSpace } from "../api/queries";
import { PageTree } from "./PageTree";
import styles from "./Sidebar.module.css";

export function Sidebar({
  spaceKey,
  currentPageId,
}: {
  spaceKey: string;
  currentPageId: string | null;
}) {
  const space = useSpace(spaceKey);
  const canEdit = space.data?.role === "editor" || space.data?.role === "admin";
  return (
    <aside className={styles.sidebar} data-print="hide" aria-label="Space navigation">
      <div className={styles.head}>
        <Link to={`/spaces/${spaceKey}`} className={styles.title}>
          {space.data?.name ?? spaceKey}
        </Link>
        <span className="muted">{spaceKey}</span>
      </div>
      <div className={styles.links}>
        {canEdit && !space.data?.archived && <Link to={`/spaces/${spaceKey}/new`}>+ New page</Link>}
        {space.data?.role === "admin" && (
          <Link to={`/spaces/${spaceKey}/settings`}>Space settings</Link>
        )}
      </div>
      {space.data?.archived && <div className={styles.archived}>Archived (read-only)</div>}
      <PageTree
        spaceKey={spaceKey}
        currentPageId={currentPageId}
        canEdit={canEdit && !space.data?.archived}
      />
    </aside>
  );
}
