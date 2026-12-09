import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ApiError, api, unwrap } from "../api/client";
import { usePage, useInvalidatePage } from "../api/queries";
import { WikiEditor } from "../editor/WikiEditor";
import { MergeDialog, conflictFrom, type ConflictInfo } from "../components/MergeDialog";
import { useAutosave, useEditLock } from "./editHooks";
import styles from "./PageEdit.module.css";

export function PageEdit() {
  const { id = "" } = useParams();
  const page = usePage(id);
  const draft = useQuery({
    queryKey: ["draft", id],
    queryFn: () =>
      unwrap(api.GET("/api/v1/pages/{page_id}/draft", { params: { path: { page_id: id } } })),
    staleTime: Infinity,
  });
  if (page.isLoading || draft.isLoading) return <div className="muted">Loading editor…</div>;
  if (page.error || !page.data)
    return <div className="error">{page.error?.message ?? "Page not found"}</div>;
  const d = draft.data;
  return (
    <EditForm
      key={id}
      pageId={id}
      spaceKey={page.data.space_key}
      initial={{
        title: d?.title ?? page.data.title,
        markdown: d?.markdown ?? page.data.markdown,
        baseVersion: d?.base_version ?? page.data.version,
      }}
      resumed={Boolean(d)}
      liveVersion={page.data.version}
    />
  );
}

interface FormProps {
  pageId: string;
  spaceKey: string;
  initial: { title: string; markdown: string; baseVersion: number };
  resumed: boolean;
  liveVersion: number;
}

function EditForm({ pageId, spaceKey, initial, resumed, liveVersion }: FormProps) {
  const navigate = useNavigate();
  const invalidate = useInvalidatePage();
  const [title, setTitle] = useState(initial.title);
  const [markdown, setMarkdown] = useState(initial.markdown);
  const [baseVersion, setBaseVersion] = useState(initial.baseVersion);
  const [message, setMessage] = useState("");
  const [dirty, setDirty] = useState(false);
  const [conflict, setConflict] = useState<ConflictInfo | null>(null);
  const lock = useEditLock(pageId);
  const autosave = useAutosave(pageId, { title, markdown, baseVersion }, dirty);

  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => {
      if (dirty) e.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const publish = useMutation({
    mutationFn: (v: { markdown: string; base: number }) =>
      unwrap(
        api.PUT("/api/v1/pages/{page_id}", {
          params: { path: { page_id: pageId } },
          body: { markdown: v.markdown, base_version: v.base, title, message, mode: "replace" },
        }),
      ),
    onSuccess: async (result) => {
      setDirty(false);
      await unwrap(
        api.DELETE("/api/v1/pages/{page_id}/draft", { params: { path: { page_id: pageId } } }),
      ).catch(() => undefined);
      invalidate(pageId, spaceKey);
      if (result.status === "pending_review") window.alert("Your edit was submitted for review.");
      void navigate(`/pages/${pageId}`);
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409) {
        const info = conflictFrom(error.details, markdown);
        if (info) setConflict(info);
      }
    },
  });

  const discard = async () => {
    if (dirty && !window.confirm("Discard your unpublished changes?")) return;
    setDirty(false);
    await unwrap(
      api.DELETE("/api/v1/pages/{page_id}/draft", { params: { path: { page_id: pageId } } }),
    ).catch(() => undefined);
    void navigate(`/pages/${pageId}`);
  };

  const someoneElse = lock && !lock.held_by_me && lock.holder_name;
  return (
    <div className={styles.wrap}>
      {someoneElse && <div className={styles.warn}>⚠ {lock.holder_name} is editing this page.</div>}
      {resumed && <div className={styles.note}>Resumed your unpublished draft.</div>}
      {initial.baseVersion !== liveVersion && (
        <div className={styles.warn}>
          The page has changed since this draft was started (v{initial.baseVersion} → v{liveVersion}
          ). Publishing will ask you to merge.
        </div>
      )}
      <input
        className={styles.title}
        aria-label="Title"
        value={title}
        onChange={(e) => {
          setTitle(e.target.value);
          setDirty(true);
        }}
      />
      <WikiEditor
        markdown={initial.markdown}
        pageId={pageId}
        spaceKey={spaceKey}
        onChange={(md) => {
          setMarkdown(md);
          setDirty(true);
        }}
      />
      <div className={styles.footer} data-print="hide">
        <input
          aria-label="Change message"
          placeholder="What changed? (optional)"
          value={message}
          onChange={(e) => setMessage(e.target.value)}
        />
        <span className="muted">
          {autosave.error ??
            (autosave.savedAt
              ? `Draft saved ${autosave.savedAt.toLocaleTimeString()}`
              : dirty
                ? "Unsaved"
                : "")}
        </span>
        <span style={{ flex: 1 }} />
        <button type="button" onClick={() => void discard()}>
          Cancel
        </button>
        <button
          type="button"
          className="primary"
          disabled={publish.isPending || !title.trim()}
          onClick={() => publish.mutate({ markdown, base: baseVersion })}
        >
          {publish.isPending ? "Publishing…" : "Publish"}
        </button>
      </div>
      {publish.error && !conflict && <div className="error">{publish.error.message}</div>}
      {conflict && (
        <MergeDialog
          conflict={conflict}
          onCancel={() => setConflict(null)}
          onResolve={(merged, base) => {
            setConflict(null);
            setMarkdown(merged);
            setBaseVersion(base);
            publish.mutate({ markdown: merged, base });
          }}
        />
      )}
    </div>
  );
}
