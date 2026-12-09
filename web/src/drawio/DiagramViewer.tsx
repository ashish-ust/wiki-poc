import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, unwrap } from "../api/client";
import { loadViewer, viewerConfig } from "./loadViewer";
import { sanitizeDiagramXml } from "./sanitizeXml";

interface Props {
  pageId: string;
  filename: string;
  height?: number | undefined;
  page?: number | undefined;
}

export function diagramQueryKey(pageId: string, filename: string) {
  return ["diagram", pageId, filename] as const;
}

/** Renders a stored draw.io diagram with the self-hosted viewer (pages as tabs, zoom, lightbox). */
export function DiagramViewer({ pageId, filename, height, page }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const [error, setError] = useState<string | null>(null);
  const diagram = useQuery({
    queryKey: diagramQueryKey(pageId, filename),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/pages/{page_id}/diagrams/{filename}", {
          params: { path: { page_id: pageId, filename } },
        }),
      ),
    retry: false,
  });

  useEffect(() => {
    const el = host.current;
    const xml = diagram.data?.xml;
    if (!el || !xml) return;
    let cancelled = false;
    loadViewer()
      .then((viewer) => {
        if (cancelled) return;
        el.replaceChildren();
        const div = document.createElement("div");
        div.className = "mxgraph";
        div.setAttribute(
          "data-mxgraph",
          JSON.stringify(viewerConfig(sanitizeDiagramXml(xml), page)),
        );
        el.appendChild(div);
        viewer.createViewerForElement(div);
        setError(null);
      })
      .catch((e: unknown) => {
        if (!cancelled) setError(e instanceof Error ? e.message : String(e));
      });
    return () => {
      cancelled = true;
    };
  }, [diagram.data?.xml, page]);

  if (diagram.isLoading) return <div className="muted">Loading diagram…</div>;
  if (diagram.error)
    return (
      <div className="error">
        Diagram {filename}: {diagram.error.message}
      </div>
    );
  return (
    <div>
      <div
        ref={host}
        data-testid="diagram-viewer"
        style={{ minHeight: height ? `${String(height)}px` : undefined }}
      />
      {error && (
        <div className="muted">
          {error}
          {diagram.data?.text && <pre style={{ whiteSpace: "pre-wrap" }}>{diagram.data.text}</pre>}
        </div>
      )}
    </div>
  );
}
