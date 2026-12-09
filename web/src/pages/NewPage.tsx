import { useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { Editor } from "@tiptap/react";
import { api, unwrap } from "../api/client";
import { keys, useTemplates } from "../api/queries";
import { WikiEditor } from "../editor/WikiEditor";
import styles from "./PageEdit.module.css";

export function NewPage() {
  const { key = "" } = useParams();
  const [params] = useSearchParams();
  const parentId = params.get("parent");
  const navigate = useNavigate();
  const client = useQueryClient();
  const templates = useTemplates(key);
  const [title, setTitle] = useState(params.get("title") ?? "");
  const [markdown, setMarkdown] = useState("");
  const [editor, setEditor] = useState<Editor | null>(null);

  const create = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/v1/pages", {
          body: {
            space_key: key,
            title: title.trim(),
            markdown,
            parent_id: parentId,
            message: "Created page",
          },
        }),
      ),
    onSuccess: (result) => {
      void client.invalidateQueries({ queryKey: keys.treeAll(key) });
      if (result.page) void navigate(`/pages/${result.page.id}`);
      else void navigate(`/spaces/${key}`);
    },
  });

  const applyTemplate = (name: string) => {
    const tpl = templates.data?.find((t) => t.name === name);
    if (!tpl || !editor) return;
    if (markdown.trim() && !window.confirm("Replace the current content with the template?"))
      return;
    editor.commands.setContent(tpl.markdown, { contentType: "markdown" });
    setMarkdown(editor.getMarkdown());
  };

  return (
    <div className={styles.wrap}>
      <div className="row">
        <h2 style={{ margin: 0, flex: 1 }}>New page in {key}</h2>
        {(templates.data?.length ?? 0) > 0 && (
          <select aria-label="Template" value="" onChange={(e) => applyTemplate(e.target.value)}>
            <option value="">Start from template…</option>
            {templates.data?.map((t) => (
              <option key={t.name} value={t.name}>
                {t.name}
              </option>
            ))}
          </select>
        )}
      </div>
      <input
        className={styles.title}
        aria-label="Title"
        placeholder="Page title"
        value={title}
        onChange={(e) => setTitle(e.target.value)}
        autoFocus
      />
      <WikiEditor
        markdown=""
        pageId={null}
        spaceKey={key}
        onChange={setMarkdown}
        onReady={setEditor}
      />
      <div className={styles.footer}>
        <span className="muted">
          Attachments and diagrams can be added after the page is created.
        </span>
        <span style={{ flex: 1 }} />
        <button type="button" onClick={() => void navigate(-1)}>
          Cancel
        </button>
        <button
          type="button"
          className="primary"
          disabled={!title.trim() || create.isPending}
          onClick={() => create.mutate()}
        >
          {create.isPending ? "Creating…" : "Create"}
        </button>
      </div>
      {create.error && <div className="error">{create.error.message}</div>}
    </div>
  );
}
