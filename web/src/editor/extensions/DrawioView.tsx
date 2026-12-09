import { useState } from "react";
import { NodeViewWrapper, type ReactNodeViewProps } from "@tiptap/react";
import { DiagramViewer } from "../../drawio/DiagramViewer";
import { DiagramEditor } from "../../drawio/DiagramEditor";
import { useWikiEditor } from "../EditorContext";

export function DrawioView({ node, editor, selected }: ReactNodeViewProps) {
  const { pageId } = useWikiEditor();
  const [editing, setEditing] = useState(false);
  const file = String(node.attrs.file ?? "");
  const height = Number(node.attrs.height ?? 0) || undefined;
  const page = Number(node.attrs.page ?? 0) || undefined;
  return (
    <NodeViewWrapper
      className={selected ? "diagram ProseMirror-selectednode" : "diagram"}
      data-drawio=""
    >
      <div className="diagram-toolbar" contentEditable={false}>
        <span>📐 {file}</span>
        {editor.isEditable && pageId && (
          <button type="button" onClick={() => setEditing(true)}>
            Edit diagram
          </button>
        )}
      </div>
      <div contentEditable={false}>
        {pageId ? (
          <DiagramViewer pageId={pageId} filename={file} height={height} page={page} />
        ) : (
          <div className="muted">Save the page to attach diagrams.</div>
        )}
      </div>
      {editing && pageId && (
        <DiagramEditor pageId={pageId} filename={file} onClose={() => setEditing(false)} />
      )}
    </NodeViewWrapper>
  );
}
