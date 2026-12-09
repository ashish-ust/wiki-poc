import { useState, type SyntheticEvent } from "react";
import { Link, useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { api, unwrap } from "../api/client";
import { useSpaces } from "../api/queries";
import { renderHighlights } from "../lib/highlight";
import styles from "./SearchPage.module.css";

const MODES = ["hybrid", "keyword", "semantic"] as const;
type Mode = (typeof MODES)[number];

export function SearchPage() {
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const mode = (params.get("mode") ?? "hybrid") as Mode;
  const space = params.get("space") ?? "";
  const label = params.get("label") ?? "";
  const [draft, setDraft] = useState(q);
  const spaces = useSpaces();
  const labels = useQuery({
    queryKey: ["labels"],
    queryFn: () => unwrap(api.GET("/api/v1/labels")),
  });

  const results = useQuery({
    queryKey: ["search", q, mode, space, label],
    enabled: q.trim().length > 0,
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/search", {
          params: { query: { q, mode, space: space || null, label: label || null, limit: 20 } },
        }),
      ),
  });

  const set = (patch: Record<string, string>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(patch)) {
      if (v) next.set(k, v);
      else next.delete(k);
    }
    setParams(next);
  };
  const submit = (e: SyntheticEvent) => {
    e.preventDefault();
    set({ q: draft.trim() });
  };

  return (
    <div className="stack">
      <h1 style={{ margin: 0 }}>Search</h1>
      <form onSubmit={submit} className={styles.form} role="search">
        <input
          type="search"
          aria-label="Search query"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Search pages and diagrams"
          autoFocus
        />
        <select aria-label="Mode" value={mode} onChange={(e) => set({ mode: e.target.value })}>
          {MODES.map((m) => (
            <option key={m} value={m}>
              {m}
            </option>
          ))}
        </select>
        <select aria-label="Space" value={space} onChange={(e) => set({ space: e.target.value })}>
          <option value="">All spaces</option>
          {(spaces.data ?? []).map((s) => (
            <option key={s.key} value={s.key}>
              {s.name}
            </option>
          ))}
        </select>
        <select aria-label="Label" value={label} onChange={(e) => set({ label: e.target.value })}>
          <option value="">Any label</option>
          {(labels.data ?? []).map((l) => (
            <option key={l.label} value={l.label}>
              {l.label} ({l.count})
            </option>
          ))}
        </select>
        <button type="submit" className="primary">
          Search
        </button>
      </form>
      {results.isFetching && <div className="muted">Searching…</div>}
      {results.error && <div className="error">{results.error.message}</div>}
      {results.data?.length === 0 && <p className="muted">No results for “{q}”.</p>}
      <ol className={styles.results} data-testid="search-results">
        {(results.data ?? []).map((r) => (
          <li key={`${r.page_id}#${r.anchor}`}>
            <Link
              to={`/pages/${r.page_id}${r.anchor ? `#${r.anchor}` : ""}`}
              className={styles.title}
            >
              {r.title}
            </Link>
            <div className={styles.path}>{r.path}</div>
            <div className={styles.snippet}>{renderHighlights(r.snippet)}</div>
          </li>
        ))}
      </ol>
    </div>
  );
}
