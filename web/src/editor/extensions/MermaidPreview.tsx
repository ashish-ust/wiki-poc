import { useEffect, useId, useState } from "react";
import { sanitizeSvg } from "../../lib/sanitize";

let initialised = false;

async function renderMermaid(id: string, source: string): Promise<string> {
  const { default: mermaid } = await import("mermaid");
  if (!initialised) {
    const dark = window.matchMedia("(prefers-color-scheme: dark)").matches;
    mermaid.initialize({
      startOnLoad: false,
      securityLevel: "strict",
      theme: dark ? "dark" : "default",
    });
    initialised = true;
  }
  const { svg } = await mermaid.render(id, source);
  return svg;
}

interface Rendered {
  source: string;
  svg: string;
  error: string | null;
}

/** Renders a mermaid diagram (strict security level, output sanitised). */
export function MermaidPreview({ source }: { source: string }) {
  const id = `mmd-${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  const [rendered, setRendered] = useState<Rendered | null>(null);

  useEffect(() => {
    if (!source.trim()) return;
    let cancelled = false;
    const timer = window.setTimeout(() => {
      renderMermaid(id, source)
        .then((svg) => {
          if (!cancelled) setRendered({ source, svg: sanitizeSvg(svg), error: null });
        })
        .catch((e: unknown) => {
          if (!cancelled)
            setRendered({
              source,
              svg: "",
              error: e instanceof Error ? e.message : "Invalid mermaid diagram",
            });
        });
    }, 250);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [id, source]);

  if (!source.trim() || !rendered) return null;
  if (rendered.error) return <div className="error">Mermaid: {rendered.error}</div>;
  return <div dangerouslySetInnerHTML={{ __html: rendered.svg }} />;
}
