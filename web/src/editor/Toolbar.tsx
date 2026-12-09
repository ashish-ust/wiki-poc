import { useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { keys } from "../api/queries";
import { useEditorState, type Editor } from "@tiptap/react";
import { uploadAttachment } from "../api/upload";
import { attachmentUrl } from "../api/client";
import { isDiagramFile } from "../drawio/loadViewer";
import { PANEL_KINDS } from "./directives";
import { STATUS_COLORS } from "./extensions/status";
import styles from "./Toolbar.module.css";

interface Props {
  editor: Editor;
  pageId: string | null;
}

function Btn(props: {
  label: string;
  title?: string;
  active?: boolean;
  disabled?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      className={props.active ? styles.active : undefined}
      title={props.title ?? props.label}
      aria-label={props.title ?? props.label}
      aria-pressed={props.active}
      disabled={props.disabled}
      onMouseDown={(e) => e.preventDefault()}
      onClick={props.onClick}
    >
      {props.label}
    </button>
  );
}

export function Toolbar({ editor, pageId }: Props) {
  const fileInput = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const client = useQueryClient();
  const state = useEditorState({
    editor,
    selector: ({ editor: e }) => ({
      bold: e.isActive("bold"),
      italic: e.isActive("italic"),
      strike: e.isActive("strike"),
      code: e.isActive("code"),
      link: e.isActive("link"),
      h1: e.isActive("heading", { level: 1 }),
      h2: e.isActive("heading", { level: 2 }),
      h3: e.isActive("heading", { level: 3 }),
      bullet: e.isActive("bulletList"),
      ordered: e.isActive("orderedList"),
      task: e.isActive("taskList"),
      quote: e.isActive("blockquote"),
      table: e.isActive("table"),
      canUndo: e.can().undo(),
      canRedo: e.can().redo(),
    }),
  });
  const chain = () => editor.chain().focus();

  const setLink = () => {
    const previous = (editor.getAttributes("link").href as string | undefined) ?? "";
    const href = window.prompt("Link URL (empty to remove)", previous);
    if (href === null) return;
    if (!href) chain().unsetLink().run();
    else chain().extendMarkRange("link").setLink({ href }).run();
  };

  const insertStatus = () => {
    const text = window.prompt("Status text", "IN PROGRESS");
    if (!text) return;
    const color = window.prompt(`Colour (${STATUS_COLORS.join(", ")})`, "blue") ?? "grey";
    chain()
      .insertStatus(text.toUpperCase(), STATUS_COLORS.includes(color as never) ? color : "grey")
      .run();
  };

  const newDiagram = () => {
    const name = window.prompt("Diagram file name", "diagram.drawio");
    if (!name) return;
    chain()
      .insertDrawio(name.endsWith(".drawio") ? name : `${name}.drawio`)
      .run();
  };

  const onFiles = async (files: FileList | null) => {
    if (!files || !pageId) return;
    for (const file of Array.from(files)) {
      setBusy(`Uploading ${file.name}…`);
      try {
        const saved = await uploadAttachment(pageId, file);
        if (saved.is_diagram || isDiagramFile(file.name)) chain().insertDrawio(saved.name).run();
        else if (saved.content_type.startsWith("image/"))
          chain()
            .setImage({ src: attachmentUrl(pageId, saved.name), alt: saved.name })
            .run();
        else
          chain()
            .insertContent({
              type: "text",
              text: saved.name,
              marks: [{ type: "link", attrs: { href: attachmentUrl(pageId, saved.name) } }],
            })
            .run();
      } catch (e) {
        window.alert(e instanceof Error ? e.message : "Upload failed");
      }
    }
    setBusy(null);
    void client.invalidateQueries({ queryKey: keys.attachments(pageId) });
  };

  return (
    <div className={styles.toolbar} role="toolbar" aria-label="Formatting" data-print="hide">
      <Btn label="↶" title="Undo" disabled={!state.canUndo} onClick={() => chain().undo().run()} />
      <Btn label="↷" title="Redo" disabled={!state.canRedo} onClick={() => chain().redo().run()} />
      <span className={styles.sep} />
      <Btn
        label="H1"
        title="Heading 1"
        active={state.h1}
        onClick={() => chain().toggleHeading({ level: 1 }).run()}
      />
      <Btn
        label="H2"
        title="Heading 2"
        active={state.h2}
        onClick={() => chain().toggleHeading({ level: 2 }).run()}
      />
      <Btn
        label="H3"
        title="Heading 3"
        active={state.h3}
        onClick={() => chain().toggleHeading({ level: 3 }).run()}
      />
      <span className={styles.sep} />
      <Btn label="B" title="Bold" active={state.bold} onClick={() => chain().toggleBold().run()} />
      <Btn
        label="I"
        title="Italic"
        active={state.italic}
        onClick={() => chain().toggleItalic().run()}
      />
      <Btn
        label="S"
        title="Strikethrough"
        active={state.strike}
        onClick={() => chain().toggleStrike().run()}
      />
      <Btn
        label="</>"
        title="Inline code"
        active={state.code}
        onClick={() => chain().toggleCode().run()}
      />
      <Btn label="🔗" title="Link" active={state.link} onClick={setLink} />
      <Btn label="[[ ]]" title="Link to page" onClick={() => chain().insertContent("[[").run()} />
      <span className={styles.sep} />
      <Btn
        label="•"
        title="Bullet list"
        active={state.bullet}
        onClick={() => chain().toggleBulletList().run()}
      />
      <Btn
        label="1."
        title="Numbered list"
        active={state.ordered}
        onClick={() => chain().toggleOrderedList().run()}
      />
      <Btn
        label="☑"
        title="Task list"
        active={state.task}
        onClick={() => chain().toggleTaskList().run()}
      />
      <Btn
        label="❝"
        title="Quote"
        active={state.quote}
        onClick={() => chain().toggleBlockquote().run()}
      />
      <Btn label="{ }" title="Code block" onClick={() => chain().toggleCodeBlock().run()} />
      <Btn label="―" title="Divider" onClick={() => chain().setHorizontalRule().run()} />
      <span className={styles.sep} />
      <Btn
        label="▦"
        title="Insert table"
        onClick={() => chain().insertTable({ rows: 3, cols: 3, withHeaderRow: true }).run()}
      />
      {state.table && (
        <>
          <Btn label="+row" title="Add row" onClick={() => chain().addRowAfter().run()} />
          <Btn label="+col" title="Add column" onClick={() => chain().addColumnAfter().run()} />
          <Btn label="−row" title="Delete row" onClick={() => chain().deleteRow().run()} />
          <Btn label="−col" title="Delete column" onClick={() => chain().deleteColumn().run()} />
          <Btn label="✕▦" title="Delete table" onClick={() => chain().deleteTable().run()} />
        </>
      )}
      <span className={styles.sep} />
      <select
        aria-label="Insert panel"
        value=""
        onChange={(e) => {
          if (e.target.value)
            chain()
              .insertPanel(e.target.value as (typeof PANEL_KINDS)[number])
              .run();
        }}
      >
        <option value="">Panel…</option>
        {PANEL_KINDS.map((k) => (
          <option key={k} value={k}>
            {k}
          </option>
        ))}
      </select>
      <Btn label="▸ Expand" title="Expand section" onClick={() => chain().insertExpand().run()} />
      <Btn label="Status" title="Status lozenge" onClick={insertStatus} />
      <Btn label="TOC" title="Table of contents" onClick={() => chain().insertToc().run()} />
      <Btn
        label="Mermaid"
        title="Mermaid diagram"
        onClick={() =>
          chain()
            .insertContent({
              type: "codeBlock",
              attrs: { language: "mermaid" },
              content: [{ type: "text", text: "graph TD\n  A --> B" }],
            })
            .run()
        }
      />
      <Btn
        label="📐 New diagram"
        title="New draw.io diagram"
        disabled={!pageId}
        onClick={newDiagram}
      />
      <Btn
        label="📎 Upload"
        title={pageId ? "Upload image, file or diagram" : "Publish the page first to upload files"}
        disabled={!pageId}
        onClick={() => fileInput.current?.click()}
      />
      <input
        ref={fileInput}
        type="file"
        multiple
        hidden
        data-testid="editor-upload"
        onChange={(e) => {
          void onFiles(e.target.files);
          e.target.value = "";
        }}
      />
      {busy && <span className="muted">{busy}</span>}
    </div>
  );
}
