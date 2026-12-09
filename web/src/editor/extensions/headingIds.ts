import { Extension } from "@tiptap/core";
import type { Node as PMNode } from "@tiptap/pm/model";
import { Plugin, PluginKey } from "@tiptap/pm/state";
import { Decoration, DecorationSet } from "@tiptap/pm/view";
import { slugger } from "../../lib/slug";

export interface HeadingInfo {
  level: number;
  text: string;
  slug: string;
  pos: number;
}

/** Headings with GitHub-style unique slugs, in document order. */
export function collectHeadings(doc: PMNode): HeadingInfo[] {
  const next = slugger();
  const out: HeadingInfo[] = [];
  doc.descendants((node, pos) => {
    if (node.type.name === "heading") {
      const text = node.textContent;
      out.push({ level: Number(node.attrs.level ?? 1), text, slug: next(text), pos });
      return false;
    }
    return node.type.name !== "codeBlock";
  });
  return out;
}

function decorations(doc: PMNode): DecorationSet {
  const decos = collectHeadings(doc).map((h) => {
    const node = doc.nodeAt(h.pos);
    return Decoration.node(h.pos, h.pos + (node?.nodeSize ?? 1), { id: h.slug });
  });
  return DecorationSet.create(doc, decos);
}

const key = new PluginKey<DecorationSet>("headingIds");

/** Gives every heading an `id` so `/pages/{id}#anchor` citation links land on it. */
export const HeadingIds = Extension.create({
  name: "headingIds",
  addProseMirrorPlugins() {
    return [
      new Plugin<DecorationSet>({
        key,
        state: {
          init: (_, state) => decorations(state.doc),
          apply: (tr, old) => (tr.docChanged ? decorations(tr.doc) : old),
        },
        props: {
          decorations: (state) => key.getState(state),
        },
      }),
    ];
  },
});
