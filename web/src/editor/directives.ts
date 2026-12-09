/**
 * Shared helpers for the wiki's Markdown directives. The grammar mirrors app/core/markdown.py:
 *   container  :::info|note|warning|tip|expand{attrs} … :::
 *   leaf       ::toc   ::drawio[file.drawio]{page=1 height=520}
 *   inline     ::status[TEXT]{color=green}   [[Title]]   [[Title|label]]
 */
export const PANEL_KINDS = ["info", "note", "warning", "tip"] as const;
export type PanelKind = (typeof PANEL_KINDS)[number];
export const CONTAINER_KINDS = [...PANEL_KINDS, "expand"] as const;

const ATTR_RE = /(\w+)=(?:"([^"]*)"|(\S+))/g;

export function parseAttrs(raw: string | null | undefined): Record<string, string> {
  if (!raw) return {};
  const inner = raw.trim().replace(/^\{/, "").replace(/\}$/, "");
  const out: Record<string, string> = {};
  for (const m of inner.matchAll(ATTR_RE)) {
    const key = m[1];
    if (key) out[key] = m[2] ?? m[3] ?? "";
  }
  return out;
}

/** `{a=1 b="two words"}`; empty string when there is nothing to write. Keys keep their order. */
export function serializeAttrs(attrs: Record<string, string | number | null | undefined>): string {
  const parts: string[] = [];
  for (const [key, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === "") continue;
    const text = String(value)
      .replace(/"/g, "'")
      .replace(/[\r\n]+/g, " ");
    parts.push(/^[^\s"{}]+$/.test(text) ? `${key}=${text}` : `${key}="${text}"`);
  }
  return parts.length ? `{${parts.join(" ")}}` : "";
}

export interface ContainerMatch {
  kind: string;
  attrs: Record<string, string>;
  body: string;
  raw: string;
}

const OPEN_RE = /^:::(\w+)(\{[^\n]*\})?[ \t]*(?:\n|$)/;
const LINE_OPEN_RE = /^:::(\w+)(\{.*\})?\s*$/;
const LINE_CLOSE_RE = /^:::\s*$/;
const FENCE_RE = /^\s{0,3}(`{3,}|~{3,})/;

/** Match a container directive at the start of `src`, honouring nesting and code fences. */
export function matchContainer(src: string, kinds: readonly string[]): ContainerMatch | null {
  const open = OPEN_RE.exec(src);
  if (!open?.[1] || !kinds.includes(open[1])) return null;
  const lines = src.slice(open[0].length).split("\n");
  let depth = 1;
  let fence: string | null = null;
  const body: string[] = [];
  let consumed = open[0].length;
  for (const [i, line] of lines.entries()) {
    const isLast = i === lines.length - 1;
    consumed += line.length + (isLast ? 0 : 1);
    const f = FENCE_RE.exec(line);
    if (fence) {
      if (f?.[1] && f[1][0] === fence[0] && f[1].length >= fence.length) fence = null;
    } else if (f?.[1]) {
      fence = f[1];
    } else if (LINE_OPEN_RE.test(line)) {
      depth += 1;
    } else if (LINE_CLOSE_RE.test(line)) {
      depth -= 1;
      if (depth === 0) {
        return {
          kind: open[1],
          attrs: parseAttrs(open[2]),
          body: body.join("\n"),
          raw: src.slice(0, consumed),
        };
      }
    }
    body.push(line);
  }
  return null;
}

/** Index of the first line in `src` that starts with `prefix`, for marked's `start` hook. */
export function lineStart(src: string, re: RegExp): number {
  const m = re.exec(src);
  return m ? m.index : -1;
}
