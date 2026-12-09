import { Node, mergeAttributes, nodeInputRule, type JSONContent } from "@tiptap/core";

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    wikiLink: { insertWikiLink: (title: string, label?: string | null) => ReturnType };
  }
}

const LINK_RE = /^\[\[([^\]|\n]+)(?:\|([^\]\n]+))?\]\]/;

/** Href used for a `[[Title]]` link; the /resolve route turns it into a page id. */
export function wikiLinkHref(title: string): string {
  return `/resolve/${encodeURIComponent(title)}`;
}

/** `[[Page title]]` and `[[Page title|label]]` links between pages. */
export const WikiLink = Node.create({
  name: "wikiLink",
  group: "inline",
  inline: true,
  atom: true,
  selectable: true,

  addAttributes() {
    return {
      title: { default: "" },
      label: { default: null },
    };
  },

  parseHTML() {
    return [
      {
        tag: "a[data-wiki-link]",
        getAttrs: (el) => ({
          title: el.getAttribute("data-title") ?? "",
          label: el.getAttribute("data-label"),
        }),
      },
    ];
  },

  renderHTML({ node, HTMLAttributes }) {
    const title = String(node.attrs.title);
    const label = node.attrs.label ? String(node.attrs.label) : null;
    return [
      "a",
      mergeAttributes(HTMLAttributes, {
        "data-wiki-link": "",
        "data-title": title,
        ...(label ? { "data-label": label } : {}),
        href: wikiLinkHref(title),
        class: "wiki-link",
      }),
      label ?? title,
    ];
  },

  renderText({ node }) {
    return String(node.attrs.label ?? node.attrs.title);
  },

  addCommands() {
    return {
      insertWikiLink:
        (title, label = null) =>
        ({ commands }) =>
          commands.insertContent({ type: this.name, attrs: { title, label } }),
    };
  },

  addInputRules() {
    return [
      nodeInputRule({
        find: /\[\[([^\]|\n]+)(?:\|([^\]\n]+))?\]\]$/,
        type: this.type,
        getAttributes: (match) => ({
          title: (match[1] ?? "").trim(),
          label: match[2]?.trim() ?? null,
        }),
      }),
    ];
  },

  markdownTokenizer: {
    name: "wikiLink",
    level: "inline",
    start: (src: string) => src.indexOf("[["),
    tokenize(src) {
      const m = LINK_RE.exec(src);
      if (!m) return undefined;
      return {
        type: "wikiLink",
        raw: m[0],
        title: (m[1] ?? "").trim(),
        label: m[2]?.trim() ?? null,
      };
    },
  },

  parseMarkdown(token, helpers) {
    return helpers.createNode("wikiLink", {
      title: String(token.title ?? ""),
      label: token.label ? String(token.label) : null,
    });
  },

  renderMarkdown(node: JSONContent) {
    const title = String(node.attrs?.title ?? "");
    const label = node.attrs?.label ? String(node.attrs.label) : null;
    return label ? `[[${title}|${label}]]` : `[[${title}]]`;
  },
});
