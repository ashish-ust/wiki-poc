import { slugger, slugify } from "./slug";

// Vectors produced by app/core/ids.py::slugify, so citation anchors match the backend.
const PYTHON: Record<string, string> = {
  "Hello, World! 2": "hello-world-2",
  "a_b  c": "a-b-c",
  "Ünïcode Straße": "ünïcode-straße",
  "--x--": "x",
  "!!!": "section",
  "C++ & Rust": "c-rust",
  "emoji 🚀 ok": "emoji-ok",
  "Déjà vu": "déjà-vu",
  "日本語 見出し": "日本語-見出し",
  "tab\tsep": "tab-sep",
};

describe("slugify", () => {
  it.each(Object.entries(PYTHON))("%s → %s", (input, expected) => {
    expect(slugify(input)).toBe(expected);
  });

  it("dedupes like the backend", () => {
    const next = slugger();
    expect(["Setup", "Setup", "Other", "Setup"].map(next)).toEqual([
      "setup",
      "setup-1",
      "other",
      "setup-2",
    ]);
  });
});
