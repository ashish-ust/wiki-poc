/**
 * Lazy loader for the self-hosted draw.io viewer (web/public/drawio, fetched by
 * `make fetch-drawio`). Nothing is loaded from diagrams.net.
 */
export const DRAWIO_BASE = "/drawio";

interface GraphViewerStatic {
  processElements: (className?: string) => void;
  createViewerForElement: (element: Element, callback?: (viewer: unknown) => void) => void;
}

declare global {
  interface Window {
    GraphViewer?: GraphViewerStatic;
    DRAWIO_BASE_URL?: string;
    DRAWIO_VIEWER_URL?: string;
    DRAWIO_LIGHTBOX_URL?: string;
    STYLE_PATH?: string;
    mxBasePath?: string;
  }
}

let loading: Promise<GraphViewerStatic> | null = null;

export function loadViewer(): Promise<GraphViewerStatic> {
  if (window.GraphViewer) return Promise.resolve(window.GraphViewer);
  loading ??= new Promise<GraphViewerStatic>((resolve, reject) => {
    window.DRAWIO_BASE_URL = `${window.location.origin}${DRAWIO_BASE}`;
    window.DRAWIO_VIEWER_URL = `${window.location.origin}${DRAWIO_BASE}/js/viewer-static.min.js`;
    window.DRAWIO_LIGHTBOX_URL = `${window.location.origin}${DRAWIO_BASE}`;
    const script = document.createElement("script");
    script.src = `${DRAWIO_BASE}/js/viewer-static.min.js`;
    script.async = true;
    script.onload = () => {
      if (window.GraphViewer) resolve(window.GraphViewer);
      else reject(new Error("draw.io viewer did not initialise"));
    };
    script.onerror = () => {
      loading = null;
      reject(new Error("draw.io is not installed. Run `make fetch-drawio`."));
    };
    document.head.appendChild(script);
  });
  return loading;
}

/** Viewer config for a `.mxgraph` element: page tabs, zoom, lightbox; no external links or edits. */
export function viewerConfig(xml: string, page?: number): Record<string, unknown> {
  return {
    highlight: "#0c66e4",
    nav: true,
    resize: true,
    toolbar: "pages zoom layers lightbox",
    "toolbar-nohide": true,
    lightbox: true,
    edit: null,
    xml,
    page: page !== undefined ? Math.max(0, page - 1) : 0,
  };
}

export function isDiagramFile(name: string): boolean {
  const lower = name.toLowerCase();
  return (
    lower.endsWith(".drawio") ||
    lower.endsWith(".drawio.svg") ||
    lower.endsWith(".drawio.png") ||
    lower.endsWith(".dio") ||
    lower.endsWith(".xml")
  );
}
