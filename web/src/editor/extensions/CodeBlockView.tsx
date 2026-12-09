import { NodeViewContent, NodeViewWrapper, type ReactNodeViewProps } from "@tiptap/react";
import { MermaidPreview } from "./MermaidPreview";

export function CodeBlockView({ node, editor, updateAttributes }: ReactNodeViewProps) {
  const language = (node.attrs.language as string | null) ?? "";
  const isMermaid = language === "mermaid";
  if (isMermaid && !editor.isEditable) {
    return (
      <NodeViewWrapper className="mermaid-block">
        <MermaidPreview source={node.textContent} />
        <NodeViewContent as="div" style={{ display: "none" }} />
      </NodeViewWrapper>
    );
  }
  return (
    <NodeViewWrapper>
      {editor.isEditable && (
        <div className="diagram-toolbar" contentEditable={false}>
          <input
            aria-label="Code language"
            placeholder="language"
            value={language}
            onChange={(e) => updateAttributes({ language: e.target.value || null })}
            style={{ width: 120, padding: "2px 6px" }}
          />
        </div>
      )}
      <pre>
        <NodeViewContent<"code">
          as="code"
          className={language ? `language-${language}` : undefined}
        />
      </pre>
      {isMermaid && (
        <div className="mermaid-block" contentEditable={false}>
          <MermaidPreview source={node.textContent} />
        </div>
      )}
    </NodeViewWrapper>
  );
}
