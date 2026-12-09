import { getSchema, type JSONContent } from "@tiptap/core";
import { MarkdownManager } from "@tiptap/markdown";
import { Marked } from "marked";
import { schemaExtensions } from "./extensions";

/**
 * Markdown is the source of truth. These helpers convert without an editor view
 * (used by tests, diffing and template insertion).
 */
let manager: MarkdownManager | null = null;
let schema: ReturnType<typeof getSchema> | null = null;

function get(): { manager: MarkdownManager; schema: ReturnType<typeof getSchema> } {
  const extensions = schemaExtensions();
  schema ??= getSchema(extensions);
  manager ??= new MarkdownManager({
    marked: new Marked() as never,
    indentation: { style: "space", size: 2 },
    extensions,
  });
  return { manager, schema };
}

/** Markdown → schema-validated document JSON. Throws when the result violates the schema. */
export function fromMarkdown(markdown: string): JSONContent {
  const { manager: m, schema: s } = get();
  const json = m.parse(markdown);
  return s.nodeFromJSON(json).toJSON() as JSONContent;
}

/** Document JSON → canonical Markdown (always ends with one newline). */
export function toMarkdown(doc: JSONContent): string {
  const out = get().manager.serialize(doc).replace(/\s+$/, "");
  return out ? `${out}\n` : "";
}

/** Canonical form of a Markdown string: what the editor would save. */
export function canonicalize(markdown: string): string {
  return toMarkdown(fromMarkdown(markdown));
}
