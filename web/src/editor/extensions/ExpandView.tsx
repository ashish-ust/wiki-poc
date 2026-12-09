import { NodeViewContent, NodeViewWrapper, type ReactNodeViewProps } from "@tiptap/react";

export function ExpandView({ node, updateAttributes, editor }: ReactNodeViewProps) {
  const title = String(node.attrs.title ?? "Details");
  if (!editor.isEditable) {
    return (
      <NodeViewWrapper as="details" className="expand">
        <summary contentEditable={false}>{title}</summary>
        <NodeViewContent />
      </NodeViewWrapper>
    );
  }
  return (
    <NodeViewWrapper className="expand">
      <div className="expand-title" contentEditable={false}>
        <input
          aria-label="Expand title"
          value={title}
          onChange={(e) => updateAttributes({ title: e.target.value })}
        />
      </div>
      <NodeViewContent />
    </NodeViewWrapper>
  );
}
