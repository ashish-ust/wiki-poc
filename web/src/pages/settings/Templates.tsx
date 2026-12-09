import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "../../api/client";
import { keys, useTemplates } from "../../api/queries";

export function Templates({ spaceKey }: { spaceKey: string }) {
  const client = useQueryClient();
  const templates = useTemplates(spaceKey);
  const [name, setName] = useState("");
  const [markdown, setMarkdown] = useState("");
  const refresh = () => client.invalidateQueries({ queryKey: keys.templates(spaceKey) });
  const save = useMutation({
    mutationFn: () =>
      unwrap(
        api.PUT("/api/v1/spaces/{key}/templates/{name}", {
          params: { path: { key: spaceKey, name: name.trim() } },
          body: { markdown },
        }),
      ),
    onSuccess: () => {
      setName("");
      setMarkdown("");
    },
    onSettled: refresh,
  });
  const remove = useMutation({
    mutationFn: (n: string) =>
      unwrap(
        api.DELETE("/api/v1/spaces/{key}/templates/{name}", {
          params: { path: { key: spaceKey, name: n } },
        }),
      ),
    onSettled: refresh,
  });
  return (
    <section className="stack">
      <h2>Templates</h2>
      <ul>
        {(templates.data ?? []).map((t) => (
          <li key={t.name} className="row">
            <button
              type="button"
              className="link"
              onClick={() => {
                setName(t.name);
                setMarkdown(t.markdown);
              }}
            >
              {t.name}
            </button>
            <button type="button" className="link danger" onClick={() => remove.mutate(t.name)}>
              delete
            </button>
          </li>
        ))}
      </ul>
      <input
        placeholder="Template name"
        aria-label="Template name"
        value={name}
        onChange={(e) => setName(e.target.value)}
      />
      <textarea
        placeholder={"# Decision\n\n## Context\n\n## Decision\n\n## Consequences"}
        aria-label="Template Markdown"
        value={markdown}
        rows={8}
        style={{ fontFamily: "var(--font-mono)" }}
        onChange={(e) => setMarkdown(e.target.value)}
      />
      <div>
        <button
          type="button"
          disabled={!name.trim() || save.isPending}
          onClick={() => save.mutate()}
        >
          Save template
        </button>
      </div>
      {(save.error ?? remove.error) && (
        <div className="error">{(save.error ?? remove.error)?.message}</div>
      )}
    </section>
  );
}
