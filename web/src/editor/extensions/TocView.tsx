import { NodeViewWrapper, useEditorState, type ReactNodeViewProps } from "@tiptap/react";
import { collectHeadings } from "./headingIds";

export function TocView({ editor }: ReactNodeViewProps) {
  const headings = useEditorState({
    editor,
    selector: ({ editor: e }) => collectHeadings(e.state.doc),
    equalityFn: (a, b) => JSON.stringify(a) === JSON.stringify(b),
  });
  return (
    <NodeViewWrapper as="nav" className="toc" contentEditable={false} data-toc="">
      <strong>Contents</strong>
      {headings.length === 0 ? (
        <div className="muted">No headings yet.</div>
      ) : (
        <ul>
          {headings.map((h) => (
            <li key={h.slug} style={{ marginLeft: `${String((h.level - 1) * 12)}px` }}>
              <a href={`#${h.slug}`}>{h.text}</a>
            </li>
          ))}
        </ul>
      )}
    </NodeViewWrapper>
  );
}
