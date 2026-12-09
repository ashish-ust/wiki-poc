import { useEffect, useRef, type MouseEvent } from "react";
import { EditorContent, useEditor } from "@tiptap/react";
import { useNavigate } from "react-router";
import { editorExtensions } from "./extensions";
import { WikiEditorContext } from "./EditorContext";
import { useAuthedImages } from "./useAuthedImages";

interface Props {
  markdown: string;
  pageId: string;
  spaceKey: string;
}

/** Read-only render of a page, using the same schema as the editor. */
export function Viewer({ markdown, pageId, spaceKey }: Props) {
  const navigate = useNavigate();
  const host = useRef<HTMLDivElement>(null);
  const editor = useEditor({
    extensions: editorExtensions(),
    content: markdown,
    contentType: "markdown",
    editable: false,
    immediatelyRender: true,
    editorProps: { attributes: { class: "wiki-content", "data-testid": "page-content" } },
  });

  useEffect(() => {
    if (editor.getMarkdown() !== markdown) {
      editor.commands.setContent(markdown, { contentType: "markdown", emitUpdate: false });
    }
  }, [editor, markdown]);

  // Jump to the #anchor once content is rendered (citation links land on headings).
  useEffect(() => {
    const hash = decodeURIComponent(window.location.hash.slice(1));
    if (!hash) return;
    const timer = window.setTimeout(() => document.getElementById(hash)?.scrollIntoView(), 50);
    return () => window.clearTimeout(timer);
  }, [markdown]);

  useAuthedImages(host, markdown);

  const onClick = (event: MouseEvent<HTMLDivElement>) => {
    const target = event.target as HTMLElement;
    const anchor = target.closest("a");
    if (!anchor || event.ctrlKey || event.metaKey || event.button !== 0) return;
    const href = anchor.getAttribute("href") ?? "";
    if (anchor.hasAttribute("data-wiki-link")) {
      event.preventDefault();
      void navigate(`${href}?space=${encodeURIComponent(spaceKey)}`);
    } else if (href.startsWith("#")) {
      event.preventDefault();
      document
        .getElementById(decodeURIComponent(href.slice(1)))
        ?.scrollIntoView({ behavior: "smooth" });
      window.history.replaceState(null, "", href);
    } else if (href.startsWith("/") && !href.startsWith("//") && !href.startsWith("/api/")) {
      event.preventDefault();
      void navigate(href);
    } else if (/^https?:/i.test(href)) {
      anchor.setAttribute("target", "_blank");
      anchor.setAttribute("rel", "noopener noreferrer");
    }
  };

  return (
    <WikiEditorContext.Provider value={{ pageId, spaceKey }}>
      <div ref={host} onClick={onClick}>
        <EditorContent editor={editor} />
      </div>
    </WikiEditorContext.Provider>
  );
}
