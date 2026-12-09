/**
 * GitHub-style heading slugs. Must match app/core/ids.py::slugify and the
 * de-duplication in app/core/markdown.py::headings so citation anchors resolve.
 */
const STRIP = /[^\p{L}\p{N}\p{M}_\s-]/gu;
const SPACE = /[\s_]+/g;

export function slugify(text: string): string {
  const value = text.trim().toLowerCase().replace(STRIP, "").replace(SPACE, "-");
  return value.replace(/^-+|-+$/g, "") || "section";
}

/** Returns a function that hands out unique slugs: `a`, `a-1`, `a-2`. */
export function slugger(): (text: string) => string {
  const seen = new Map<string, number>();
  return (text: string) => {
    const base = slugify(text);
    const count = seen.get(base) ?? 0;
    seen.set(base, count + 1);
    return count === 0 ? base : `${base}-${String(count)}`;
  };
}
