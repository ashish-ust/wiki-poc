import { Node, mergeAttributes, type JSONContent } from "@tiptap/core";
import { ReactNodeViewRenderer } from "@tiptap/react";
import { lineStart, matchContainer, serializeAttrs } from "../directives";
import { ExpandView } from "./ExpandView";

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    expand: { insertExpand: (title?: string) => ReturnType };
  }
}

const START_RE = /^:::expand\b/m;

/** `:::expand{title="More"}` … `:::` collapsible sections. */
export const Expand = Node.create({
  name: "expand",
  group: "block",
  content: "block+",
  defining: true,

  addAttributes() {
    return {
      title: {
        default: "Details",
        parseHTML: (el) => el.getAttribute("data-title") ?? "Details",
        renderHTML: (attrs) => ({ "data-title": String(attrs.title) }),
      },
    };
  },

  parseHTML() {
    return [{ tag: "div[data-expand]" }];
  },

  renderHTML({ HTMLAttributes }) {
    return ["div", mergeAttributes(HTMLAttributes, { "data-expand": "", class: "expand" }), 0];
  },

  addNodeView() {
    return ReactNodeViewRenderer(ExpandView);
  },

  addCommands() {
    return {
      insertExpand:
        (title = "Details") =>
        ({ commands }) =>
          commands.insertContent({
            type: this.name,
            attrs: { title },
            content: [{ type: "paragraph" }],
          }),
    };
  },

  markdownTokenizer: {
    name: "expand",
    level: "block",
    start: (src: string) => lineStart(src, START_RE),
    tokenize(src, _tokens, lexer) {
      const m = matchContainer(src, ["expand"]);
      if (!m) return undefined;
      return {
        type: "expand",
        raw: m.raw,
        title: m.attrs.title ?? "Details",
        tokens: lexer.blockTokens(m.body),
      };
    },
  },

  parseMarkdown(token, helpers) {
    const children = helpers.parseChildren(token.tokens ?? []);
    const content: JSONContent[] = children.length ? children : [{ type: "paragraph" }];
    return helpers.createNode("expand", { title: String(token.title ?? "Details") }, content);
  },

  renderMarkdown(node: JSONContent, helpers) {
    const title = String(node.attrs?.title ?? "Details");
    const body = helpers.renderChildren(node.content ?? [], "\n\n").trim();
    return `:::expand${serializeAttrs({ title })}\n${body}\n:::`;
  },
});
