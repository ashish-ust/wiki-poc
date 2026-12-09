import type { ReactNode } from "react";

/**
 * Search snippets mark hits as «term». Render them as <mark> elements
 * without ever interpreting the snippet as HTML.
 */
export function renderHighlights(snippet: string): ReactNode[] {
  const parts: ReactNode[] = [];
  const re = /«([^»]*)»/g;
  let last = 0;
  let match: RegExpExecArray | null;
  let n = 0;
  while ((match = re.exec(snippet)) !== null) {
    if (match.index > last) parts.push(snippet.slice(last, match.index));
    parts.push(<mark key={n++}>{match[1]}</mark>);
    last = match.index + match[0].length;
  }
  if (last < snippet.length) parts.push(snippet.slice(last));
  return parts;
}
