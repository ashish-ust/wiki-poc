import { Node, mergeAttributes, type JSONContent } from "@tiptap/core";
import { PANEL_KINDS, lineStart, matchContainer, type PanelKind } from "../directives";

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    panel: { insertPanel: (kind: PanelKind) => ReturnType };
  }
}

const START_RE = /^:::(?:info|note|warning|tip)\b/m;

/** `:::info|note|warning|tip` … `:::` callout panels. */
export const Panel = Node.create({
  name: "panel",
  group: "block",
  content: "block+",
  defining: true,

  addAttributes() {
    return {
      kind: {
        default: "info",
        parseHTML: (el) => el.getAttribute("data-kind") ?? "info",
        renderHTML: (attrs) => ({ "data-kind": String(attrs.kind) }),
      },
    };
  },

  parseHTML() {
    return [{ tag: "div[data-panel]" }];
  },

  renderHTML({ HTMLAttributes }) {
    return ["div", mergeAttributes(HTMLAttributes, { "data-panel": "", class: "panel" }), 0];
  },

  addCommands() {
    return {
      insertPanel:
        (kind) =>
        ({ commands }) =>
          commands.insertContent({
            type: this.name,
            attrs: { kind },
            content: [{ type: "paragraph" }],
          }),
    };
  },

  markdownTokenizer: {
    name: "panel",
    level: "block",
    start: (src: string) => lineStart(src, START_RE),
    tokenize(src, _tokens, lexer) {
      const m = matchContainer(src, PANEL_KINDS);
      if (!m) return undefined;
      return { type: "panel", raw: m.raw, kind: m.kind, tokens: lexer.blockTokens(m.body) };
    },
  },

  parseMarkdown(token, helpers) {
    const children = helpers.parseChildren(token.tokens ?? []);
    const content: JSONContent[] = children.length ? children : [{ type: "paragraph" }];
    return helpers.createNode("panel", { kind: String(token.kind ?? "info") }, content);
  },

  renderMarkdown(node: JSONContent, helpers) {
    const kind = String(node.attrs?.kind ?? "info");
    const body = helpers.renderChildren(node.content ?? [], "\n\n").trim();
    return `:::${kind}\n${body}\n:::`;
  },
});
