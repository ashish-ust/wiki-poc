import { useState, type SyntheticEvent } from "react";
import { Link, useNavigate } from "react-router";
import { useAuth } from "../auth/AuthContext";
import styles from "./TopBar.module.css";

export function TopBar({ onAsk, askOpen }: { onAsk: () => void; askOpen: boolean }) {
  const { user, logout, config } = useAuth();
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [menu, setMenu] = useState(false);

  const submit = (e: SyntheticEvent) => {
    e.preventDefault();
    if (q.trim()) void navigate(`/search?q=${encodeURIComponent(q.trim())}`);
  };

  return (
    <header className={styles.bar} data-print="hide">
      <Link to="/" className={styles.brand}>
        wiki
      </Link>
      <nav className={styles.nav}>
        <Link to="/">Spaces</Link>
        <Link to="/recent">Recent</Link>
        <Link to="/labels">Labels</Link>
      </nav>
      <form className={styles.search} onSubmit={submit} role="search">
        <input
          type="search"
          placeholder="Search"
          aria-label="Search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
      </form>
      <button type="button" className={askOpen ? "primary" : undefined} onClick={onAsk}>
        ✨ Ask AI
      </button>
      <div className={styles.user}>
        <button
          type="button"
          onClick={() => setMenu((m) => !m)}
          aria-haspopup="menu"
          aria-expanded={menu}
        >
          {user?.name || user?.email || "Account"} ▾
        </button>
        {menu && (
          <div className={styles.menu} role="menu" onClick={() => setMenu(false)}>
            <div className={styles.who}>{user?.email}</div>
            <Link role="menuitem" to="/tokens">
              API tokens
            </Link>
            {user?.is_admin && config.auth === "local" && (
              <Link role="menuitem" to="/admin/users">
                Users
              </Link>
            )}
            <button type="button" role="menuitem" className="link" onClick={() => void logout()}>
              Sign out
            </button>
          </div>
        )}
      </div>
    </header>
  );
}
