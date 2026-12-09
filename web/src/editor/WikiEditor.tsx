import { useEffect } from "react";
import { useLatest } from "../lib/useLatest";
import { EditorContent, useEditor, type Editor } from "@tiptap/react";
import { editorExtensions } from "./extensions";
import { WikiEditorContext } from "./EditorContext";
import { Toolbar } from "./Toolbar";
import { WikiLinkSuggest } from "./WikiLinkSuggest";
import styles from "./WikiEditor.module.css";

interface Props {
  markdown: string;
  pageId: string | null;
  spaceKey: string;
  onChange: (markdown: string) => void;
  onReady?: (editor: Editor) => void;
}

/** The rich-text editor. Markdown in, Markdown out; the JSON document is never stored. */
export function WikiEditor({ markdown, pageId, spaceKey, onChange, onReady }: Props) {
  const changeRef = useLatest(onChange);
  const editor = useEditor({
    extensions: editorExtensions(),
    content: markdown,
    contentType: "markdown",
    immediatelyRender: true,
    shouldRerenderOnTransaction: false,
    editorProps: {
      attributes: { class: "wiki-content", "aria-label": "Page content", spellcheck: "true" },
    },
    onUpdate: ({ editor: e }) => changeRef.current(e.getMarkdown()),
  });

  useEffect(() => {
    onReady?.(editor);
  }, [editor, onReady]);

  return (
    <WikiEditorContext.Provider value={{ pageId, spaceKey }}>
      <div className={styles.wrap}>
        <Toolbar editor={editor} pageId={pageId} />
        <div className={styles.surface}>
          <EditorContent editor={editor} />
          <WikiLinkSuggest editor={editor} spaceKey={spaceKey} />
        </div>
      </div>
    </WikiEditorContext.Provider>
  );
}
