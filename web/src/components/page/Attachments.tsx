import { useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, attachmentUrl, unwrap, type Schemas } from "../../api/client";
import { keys, useAttachments } from "../../api/queries";
import { uploadAttachment } from "../../api/upload";
import { formatBytes, formatDate } from "../../lib/format";
import { Modal } from "../Modal";
import { DiagramViewer } from "../../drawio/DiagramViewer";
import styles from "./Panels.module.css";

function Preview({
  pageId,
  file,
  onClose,
}: {
  pageId: string;
  file: Schemas["AttachmentView"];
  onClose: () => void;
}) {
  const url = attachmentUrl(pageId, file.name);
  let body;
  if (file.is_diagram) body = <DiagramViewer pageId={pageId} filename={file.name} />;
  else if (file.content_type.startsWith("image/"))
    body = <img src={url} alt={file.name} style={{ maxWidth: "100%" }} />;
  else if (file.content_type === "application/pdf")
    body = (
      <iframe
        src={url}
        title={file.name}
        style={{ width: "100%", height: "70vh", border: 0 }}
        sandbox=""
      />
    );
  else body = <a href={url}>Download {file.name}</a>;
  return (
    <Modal title={file.name} onClose={onClose} wide>
      {body}
    </Modal>
  );
}

export function Attachments({ pageId, canEdit }: { pageId: string; canEdit: boolean }) {
  const files = useAttachments(pageId);
  const client = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [preview, setPreview] = useState<Schemas["AttachmentView"] | null>(null);
  const refresh = () => client.invalidateQueries({ queryKey: keys.attachments(pageId) });

  const upload = useMutation({
    mutationFn: async (list: File[]) => {
      for (const file of list) await uploadAttachment(pageId, file);
    },
    onSettled: refresh,
  });
  const remove = useMutation({
    mutationFn: (name: string) =>
      unwrap(
        api.DELETE("/api/v1/pages/{page_id}/attachments/{name}", {
          params: { path: { page_id: pageId, name } },
        }),
      ),
    onSettled: refresh,
  });

  return (
    <section className={styles.panel} aria-label="Attachments">
      <h3>Attachments</h3>
      {files.data?.length === 0 && <div className="muted">No attachments.</div>}
      <ul className={styles.list}>
        {(files.data ?? []).map((f) => (
          <li key={f.name}>
            <button type="button" className="link" onClick={() => setPreview(f)}>
              {f.is_diagram ? "📐 " : ""}
              {f.name}
            </button>
            <span className="muted">
              {" "}
              · {formatBytes(f.size)} · v{f.version} · {formatDate(f.created_at)}
            </span>
            <a href={attachmentUrl(pageId, f.name)} download className={styles.action}>
              ⬇
            </a>
            {canEdit && (
              <button
                type="button"
                className={`link ${styles.action}`}
                aria-label={`Delete ${f.name}`}
                onClick={() => window.confirm(`Delete ${f.name}?`) && remove.mutate(f.name)}
              >
                ✕
              </button>
            )}
          </li>
        ))}
      </ul>
      {canEdit && (
        <>
          <button type="button" onClick={() => input.current?.click()} disabled={upload.isPending}>
            {upload.isPending ? "Uploading…" : "Upload files"}
          </button>
          <input
            ref={input}
            type="file"
            multiple
            hidden
            data-testid="attachment-upload"
            onChange={(e) => {
              upload.mutate(Array.from(e.target.files ?? []));
              e.target.value = "";
            }}
          />
        </>
      )}
      {upload.error && <div className="error">{upload.error.message}</div>}
      {preview && <Preview pageId={pageId} file={preview} onClose={() => setPreview(null)} />}
    </section>
  );
}
