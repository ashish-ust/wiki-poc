import { useState } from "react";
import { Link, useParams } from "react-router";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, unwrap, type Schemas } from "../../api/client";
import { keys, useSpace } from "../../api/queries";
import { useConfig } from "../../auth/AuthContext";
import { importIntoSpace, downloadFile } from "../../api/upload";
import { API_BASE } from "../../api/client";
import { Members } from "./Members";
import { Templates } from "./Templates";

function General({ space }: { space: Schemas["SpaceView"] }) {
  const config = useConfig();
  const client = useQueryClient();
  const [name, setName] = useState(space.name);
  const [description, setDescription] = useState(space.description);
  const [model, setModel] = useState(space.default_model ?? "");
  const update = useMutation({
    mutationFn: (body: Schemas["SpaceUpdate"]) =>
      unwrap(api.PATCH("/api/v1/spaces/{key}", { params: { path: { key: space.key } }, body })),
    onSuccess: (s) => {
      client.setQueryData(keys.space(space.key), s);
      void client.invalidateQueries({ queryKey: keys.spaces });
    },
  });
  return (
    <section className="stack">
      <h2>General</h2>
      <label className="stack" style={{ gap: 4 }}>
        Name
        <input value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      <label className="stack" style={{ gap: 4 }}>
        Description
        <textarea value={description} onChange={(e) => setDescription(e.target.value)} rows={3} />
      </label>
      <label className="row">
        Default Ask AI model
        <select aria-label="Default model" value={model} onChange={(e) => setModel(e.target.value)}>
          <option value="">(site default: {config.defaultModel})</option>
          {config.models.map((m) => (
            <option key={m} value={m}>
              {m}
            </option>
          ))}
        </select>
      </label>
      <label className="row">
        <input
          type="checkbox"
          checked={space.agent_edits_require_review}
          onChange={(e) => update.mutate({ agent_edits_require_review: e.target.checked })}
        />
        Agent (API token) edits need review before they are published
      </label>
      <div className="row">
        <button
          type="button"
          className="primary"
          disabled={update.isPending}
          onClick={() => update.mutate({ name, description, default_model: model || null })}
        >
          Save
        </button>
        <button type="button" onClick={() => update.mutate({ archived: !space.archived })}>
          {space.archived ? "Unarchive space" : "Archive space"}
        </button>
      </div>
      {update.error && <div className="error">{update.error.message}</div>}
      {update.isSuccess && <div className="muted">Saved.</div>}
    </section>
  );
}

function ImportExport({ spaceKey }: { spaceKey: string }) {
  const client = useQueryClient();
  const [result, setResult] = useState<string | null>(null);
  const run = useMutation({
    mutationFn: (file: File) => importIntoSpace(spaceKey, file),
    onSuccess: (r) => {
      setResult(
        `Imported ${String(r.created)} pages${r.skipped.length ? `, skipped ${r.skipped.join(", ")}` : ""}.`,
      );
      void client.invalidateQueries({ queryKey: keys.treeAll(spaceKey) });
    },
  });
  return (
    <section className="stack">
      <h2>Import and export</h2>
      <div className="row">
        <button
          type="button"
          onClick={() =>
            void downloadFile(`${API_BASE}/spaces/${spaceKey}/export`, `${spaceKey}.zip`)
          }
        >
          Export space as Markdown (.zip)
        </button>
        <label className="row">
          Import .zip or .md:
          <input
            type="file"
            accept=".zip,.md,.markdown"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) run.mutate(file);
              e.target.value = "";
            }}
          />
        </label>
      </div>
      {run.isPending && <div className="muted">Importing…</div>}
      {run.error && <div className="error">{run.error.message}</div>}
      {result && <div>{result}</div>}
    </section>
  );
}

export function SpaceSettings() {
  const { key = "" } = useParams();
  const space = useSpace(key);
  if (space.isLoading) return <div className="muted">Loading…</div>;
  if (!space.data) return <div className="error">{space.error?.message ?? "Space not found"}</div>;
  if (space.data.role !== "admin")
    return <div className="error">Only space admins can change settings.</div>;
  return (
    <div className="stack" style={{ gap: 32 }}>
      <div>
        <Link to={`/spaces/${key}`}>← {space.data.name}</Link>
        <h1 style={{ margin: "8px 0 0" }}>Space settings</h1>
      </div>
      <General space={space.data} key={space.data.id} />
      <Members spaceKey={key} />
      <Templates spaceKey={key} />
      <ImportExport spaceKey={key} />
    </div>
  );
}
