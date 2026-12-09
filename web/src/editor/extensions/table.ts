import { Table as BaseTable, TableCell, TableHeader, TableRow } from "@tiptap/extension-table";
import type { JSONContent, MarkdownRendererHelpers, RenderContext } from "@tiptap/core";

type Render = (node: JSONContent, helpers: MarkdownRendererHelpers, ctx: RenderContext) => string;

/**
 * The stock table serializer pads its output with blank lines, which grow on every
 * save. Trim them so Markdown stays a fixed point.
 */
export const Table = BaseTable.extend({
  renderMarkdown(node: JSONContent, helpers: MarkdownRendererHelpers, ctx: RenderContext) {
    const parent: Render | undefined = this.parent;
    return parent ? parent(node, helpers, ctx).trim() : "";
  },
}).configure({ resizable: false });

export const tableExtensions = [Table, TableRow, TableHeader, TableCell];
