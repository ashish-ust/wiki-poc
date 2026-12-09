import { Node, mergeAttributes } from "@tiptap/core";
import { ReactNodeViewRenderer } from "@tiptap/react";
import { TocView } from "./TocView";

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    toc: { insertToc: () => ReturnType };
  }
}

const TOC_RE = /^::toc[ \t]*(?:\n|$)/;

/** `::toc` table of contents, generated from the page headings. */
export const Toc = Node.create({
  name: "toc",
  group: "block",
  atom: true,
  selectable: true,

  parseHTML() {
    return [{ tag: "nav[data-toc]" }];
  },

  renderHTML({ HTMLAttributes }) {
    return ["nav", mergeAttributes(HTMLAttributes, { "data-toc": "", class: "toc" })];
  },

  addNodeView() {
    return ReactNodeViewRenderer(TocView);
  },

  addCommands() {
    return {
      insertToc:
        () =>
        ({ commands }) =>
          commands.insertContent({ type: this.name }),
    };
  },

  markdownTokenizer: {
    name: "toc",
    level: "block",
    start: (src: string) => {
      const m = /^::toc[ \t]*$/m.exec(src);
      return m ? m.index : -1;
    },
    tokenize(src) {
      const m = TOC_RE.exec(src);
      return m ? { type: "toc", raw: m[0] } : undefined;
    },
  },

  parseMarkdown(_token, helpers) {
    return helpers.createNode("toc");
  },

  renderMarkdown() {
    return "::toc";
  },
});
