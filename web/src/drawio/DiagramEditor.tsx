import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "../api/client";
import { diagramQueryKey } from "./DiagramViewer";
import { EMBED_URL, parseDrawioMessage, svgFromDataUri } from "./protocol";
import styles from "./DiagramEditor.module.css";

const EMPTY =
  '<mxfile><diagram name="Page-1"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/></root></mxGraphModel></diagram></mxfile>';

interface Props {
  pageId: string;
  filename: string;
  onClose: () => void;
}

/** Full-screen self-hosted draw.io editor in an iframe, speaking the embed JSON protocol. */
export function DiagramEditor({ pageId, filename, onClose }: Props) {
  const frame = useRef<HTMLIFrameElement>(null);
  const client = useQueryClient();
  const [status, setStatus] = useState("Loading editor…");
  const pending = useRef<{ xml: string; exit: boolean } | null>(null);

  useEffect(() => {
    const origin = window.location.origin;
    const post = (msg: Record<string, unknown>) =>
      frame.current?.contentWindow?.postMessage(JSON.stringify(msg), origin);

    const onMessage = (event: MessageEvent<unknown>) => {
      const msg = parseDrawioMessage(event, origin, frame.current?.contentWindow ?? null);
      if (!msg) return;
      if (msg.event === "init") {
        void unwrap(
          api.GET("/api/v1/pages/{page_id}/diagrams/{filename}", {
            params: { path: { page_id: pageId, filename } },
          }),
        )
          .then((d) => d.xml)
          .catch(() => EMPTY)
          .then((xml) => {
            post({ action: "load", xml, autosave: 0, title: filename });
            setStatus("");
          });
      } else if (msg.event === "save") {
        pending.current = { xml: msg.xml, exit: Boolean(msg.exit) };
        setStatus("Saving…");
        post({ action: "export", format: "svg", spinKey: "saving" });
      } else if (msg.event === "export" && pending.current) {
        const { xml, exit } = pending.current;
        pending.current = null;
        void unwrap(
          api.PUT("/api/v1/pages/{page_id}/diagrams/{filename}", {
            params: { path: { page_id: pageId, filename } },
            body: { xml, svg: svgFromDataUri(msg.data), message: "Edited diagram" },
          }),
        )
          .then(() => {
            void client.invalidateQueries({ queryKey: diagramQueryKey(pageId, filename) });
            post({ action: "status", message: "Saved", modified: false });
            setStatus("Saved");
            if (exit) onClose();
          })
          .catch((e: unknown) => {
            setStatus(e instanceof Error ? `Save failed: ${e.message}` : "Save failed");
          });
      } else if (msg.event === "exit") {
        onClose();
      }
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, [client, filename, onClose, pageId]);

  return (
    <div className={styles.overlay} role="dialog" aria-label={`Edit ${filename}`}>
      <div className={styles.bar}>
        <strong>{filename}</strong>
        <span className="muted">{status}</span>
        <button type="button" onClick={onClose}>
          Close
        </button>
      </div>
      <iframe ref={frame} className={styles.frame} src={EMBED_URL} title="draw.io editor" />
    </div>
  );
}
