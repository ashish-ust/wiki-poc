import { useState } from "react";
import { Outlet, useMatch } from "react-router";
import { usePage } from "../api/queries";
import { TopBar } from "./TopBar";
import { Sidebar } from "./Sidebar";
import { AskPanel } from "../components/AskPanel";
import styles from "./Shell.module.css";

/** Top bar + space sidebar + main content + Ask AI drawer. */
export function Shell() {
  const [askOpen, setAskOpen] = useState(false);
  const spaceMatch = useMatch("/spaces/:key/*");
  const pageMatch = useMatch("/pages/:id/*");
  const page = usePage(pageMatch?.params.id);
  const spaceKey = spaceMatch?.params.key ?? page.data?.space_key ?? null;
  return (
    <div className={styles.shell}>
      <TopBar onAsk={() => setAskOpen((v) => !v)} askOpen={askOpen} />
      <div className={styles.body}>
        {spaceKey && <Sidebar spaceKey={spaceKey} currentPageId={pageMatch?.params.id ?? null} />}
        <main className={styles.main}>
          <Outlet />
        </main>
        {askOpen && <AskPanel spaceKey={spaceKey} onClose={() => setAskOpen(false)} />}
      </div>
    </div>
  );
}
