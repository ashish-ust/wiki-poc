import { Link } from "react-router";
import { useBacklinks } from "../../api/queries";
import styles from "./Panels.module.css";

export function Backlinks({ pageId }: { pageId: string }) {
  const links = useBacklinks(pageId);
  return (
    <section className={styles.panel} aria-label="Backlinks">
      <h3>Linked from</h3>
      {links.data?.length === 0 && <div className="muted">No pages link here.</div>}
      <ul className={styles.list}>
        {(links.data ?? []).map((p) => (
          <li key={p.id}>
            <Link to={`/pages/${p.id}`}>{p.title}</Link>{" "}
            <span className="muted">· {p.space_key}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
