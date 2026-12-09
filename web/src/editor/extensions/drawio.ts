import { Node, mergeAttributes, type JSONContent } from "@tiptap/core";
import { ReactNodeViewRenderer } from "@tiptap/react";
import { parseAttrs, serializeAttrs } from "../directives";
import { DrawioView } from "./DrawioView";

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    drawio: { insertDrawio: (file: string) => ReturnType };
  }
}

const DRAWIO_RE = /^::drawio\[([^\]\n]+)\](\{[^\n]*\})?[ \t]*(?:\n|$)/;

/** `::drawio[file.drawio]{page=1 height=520}` diagram embeds. */
export const Drawio = Node.create({
  name: "drawio",
  group: "block",
  atom: true,
  selectable: true,
  draggable: true,

  addAttributes() {
    return {
      file: { default: "" },
      page: { default: null },
      height: { default: null },
    };
  },

  parseHTML() {
    return [
      {
        tag: "div[data-drawio]",
        getAttrs: (el) => ({
          file: el.getAttribute("data-file") ?? "",
          page: el.getAttribute("data-page"),
          height: el.getAttribute("data-height"),
        }),
      },
    ];
  },

  renderHTML({ node, HTMLAttributes }) {
    return [
      "div",
      mergeAttributes(HTMLAttributes, {
        "data-drawio": "",
        "data-file": String(node.attrs.file),
        class: "diagram",
      }),
      `Diagram: ${String(node.attrs.file)}`,
    ];
  },

  addNodeView() {
    return ReactNodeViewRenderer(DrawioView);
  },

  addCommands() {
    return {
      insertDrawio:
        (file) =>
        ({ commands }) =>
          commands.insertContent({ type: this.name, attrs: { file } }),
    };
  },

  markdownTokenizer: {
    name: "drawio",
    level: "block",
    start: (src: string) => {
      const m = /^::drawio\[/m.exec(src);
      return m ? m.index : -1;
    },
    tokenize(src) {
      const m = DRAWIO_RE.exec(src);
      if (!m) return undefined;
      const attrs = parseAttrs(m[2]);
      return {
        type: "drawio",
        raw: m[0],
        file: (m[1] ?? "").trim(),
        page: attrs.page ?? null,
        height: attrs.height ?? null,
      };
    },
  },

  parseMarkdown(token, helpers) {
    return helpers.createNode("drawio", {
      file: String(token.file ?? ""),
      page: (token.page as string | null | undefined) ?? null,
      height: (token.height as string | null | undefined) ?? null,
    });
  },

  renderMarkdown(node: JSONContent) {
    const attrs = node.attrs ?? {};
    const extra = serializeAttrs({
      page: attrs.page as string | null,
      height: attrs.height as string | null,
    });
    return `::drawio[${String(attrs.file ?? "")}]${extra}`;
  },
});
