import { Node, mergeAttributes, type JSONContent } from "@tiptap/core";
import { serializeAttrs, parseAttrs } from "../directives";

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    status: { insertStatus: (text: string, color?: string) => ReturnType };
  }
}

export const STATUS_COLORS = ["grey", "green", "yellow", "red", "blue", "purple"] as const;
const STATUS_RE = /^::status\[([^\]\n]*)\](\{[^}\n]*\})?/;

/** Inline `::status[DONE]{color=green}` lozenges. */
export const Status = Node.create({
  name: "status",
  group: "inline",
  inline: true,
  atom: true,
  selectable: true,

  addAttributes() {
    return {
      text: { default: "STATUS", parseHTML: (el) => el.textContent, renderHTML: () => ({}) },
      color: {
        default: "grey",
        parseHTML: (el) => el.getAttribute("data-color") ?? "grey",
        renderHTML: (attrs) => ({ "data-color": String(attrs.color) }),
      },
    };
  },

  parseHTML() {
    return [{ tag: "span[data-status]" }];
  },

  renderHTML({ node, HTMLAttributes }) {
    return [
      "span",
      mergeAttributes(HTMLAttributes, { "data-status": "", class: "status" }),
      String(node.attrs.text),
    ];
  },

  renderText({ node }) {
    return String(node.attrs.text);
  },

  addCommands() {
    return {
      insertStatus:
        (text, color = "grey") =>
        ({ commands }) =>
          commands.insertContent({ type: this.name, attrs: { text, color } }),
    };
  },

  markdownTokenizer: {
    name: "status",
    level: "inline",
    start: (src: string) => src.indexOf("::status["),
    tokenize(src) {
      const m = STATUS_RE.exec(src);
      if (!m) return undefined;
      const attrs = parseAttrs(m[2]);
      return { type: "status", raw: m[0], text: m[1] ?? "", color: attrs.color ?? "grey" };
    },
  },

  parseMarkdown(token, helpers) {
    return helpers.createNode("status", {
      text: token.text ?? "",
      color: String(token.color ?? "grey"),
    });
  },

  renderMarkdown(node: JSONContent) {
    const text = String(node.attrs?.text ?? "").replace(/[[\]\n]/g, "");
    const color = String(node.attrs?.color ?? "grey");
    return `::status[${text}]${color === "grey" ? "" : serializeAttrs({ color })}`;
  },
});
