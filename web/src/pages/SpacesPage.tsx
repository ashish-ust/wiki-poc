import { useState, type SyntheticEvent } from "react";
import { Link, useNavigate } from "react-router";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "../api/client";
import { keys, useSpaces } from "../api/queries";
import { RecentList } from "./RecentPage";
import styles from "./SpacesPage.module.css";

export const SPACE_KEY_RE = /^[A-Z][A-Z0-9]{1,15}$/;

function CreateSpace({ onDone }: { onDone: () => void }) {
  const [key, setKey] = useState("");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const client = useQueryClient();
  const navigate = useNavigate();
  const create = useMutation({
    mutationFn: () => unwrap(api.POST("/api/v1/spaces", { body: { key, name, description } })),
    onSuccess: (space) => {
      void client.invalidateQueries({ queryKey: keys.spaces });
      onDone();
      void navigate(`/spaces/${space.key}`);
    },
  });
  const valid = SPACE_KEY_RE.test(key) && name.trim().length > 0;
  const submit = (e: SyntheticEvent) => {
    e.preventDefault();
    if (valid) create.mutate();
  };
  return (
    <form className={styles.create} onSubmit={submit}>
      <h2>Create a space</h2>
      <label>
        Name
        <input value={name} onChange={(e) => setName(e.target.value)} required autoFocus />
      </label>
      <label>
        Key <span className="muted">(2–16 capitals/digits, e.g. ENG)</span>
        <input
          value={key}
          onChange={(e) => setKey(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ""))}
          pattern="[A-Z][A-Z0-9]{1,15}"
          required
        />
      </label>
      <label>
        Description
        <textarea value={description} onChange={(e) => setDescription(e.target.value)} rows={2} />
      </label>
      {create.error && <div className="error">{create.error.message}</div>}
      <div className="row">
        <button type="submit" className="primary" disabled={!valid || create.isPending}>
          Create space
        </button>
        <button type="button" onClick={onDone}>
          Cancel
        </button>
      </div>
    </form>
  );
}

export function SpacesPage() {
  const [archived, setArchived] = useState(false);
  const spaces = useSpaces(archived);
  const [creating, setCreating] = useState(false);
  return (
    <div className={styles.layout}>
      <section>
        <div className="row">
          <h1 style={{ flex: 1 }}>Spaces</h1>
          <label className="row muted">
            <input
              type="checkbox"
              checked={archived}
              onChange={(e) => setArchived(e.target.checked)}
            />{" "}
            Show archived
          </label>
          {!creating && (
            <button type="button" className="primary" onClick={() => setCreating(true)}>
              + Create space
            </button>
          )}
        </div>
        {creating && <CreateSpace onDone={() => setCreating(false)} />}
        {spaces.error && <div className="error">{spaces.error.message}</div>}
        {spaces.data?.length === 0 && (
          <p className="muted">No spaces yet. Create one to get started.</p>
        )}
        <div className={styles.grid}>
          {(spaces.data ?? []).map((s) => (
            <Link key={s.id} to={`/spaces/${s.key}`} className={styles.card}>
              <div className={styles.cardKey}>{s.key}</div>
              <div className={styles.cardName}>{s.name}</div>
              <div className="muted">{s.description}</div>
              <div className={styles.cardMeta}>
                {s.role}
                {s.archived && " · archived"}
              </div>
            </Link>
          ))}
        </div>
      </section>
      <aside>
        <h2>Recently updated</h2>
        <RecentList limit={12} />
      </aside>
    </div>
  );
}
