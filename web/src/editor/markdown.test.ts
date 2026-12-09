import fc from "fast-check";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { canonicalize, fromMarkdown, toMarkdown } from "./markdown";

// ----------------------------------------------------------------- generators
const word = fc.stringMatching(/^[a-z]{1,8}$/);
const words = (min: number, max: number) =>
  fc.array(word, { minLength: min, maxLength: max }).map((w) => w.join(" "));
const title = words(1, 3).map((t) => t.charAt(0).toUpperCase() + t.slice(1));

const inline = fc.oneof(
  { weight: 4, arbitrary: words(1, 4) },
  words(1, 2).map((w) => `**${w}**`),
  words(1, 2).map((w) => `*${w}*`),
  words(1, 2).map((w) => `~~${w}~~`),
  word.map((w) => `\`${w}\``),
  fc.tuple(words(1, 2), word).map(([t, p]) => `[${t}](https://example.com/${p})`),
  title.map((t) => `[[${t}]]`),
  fc.tuple(title, word).map(([t, l]) => `[[${t}|${l}]]`),
  fc
    .tuple(fc.stringMatching(/^[A-Z]{2,8}$/), fc.constantFrom("green", "red", "blue", "yellow"))
    .map(([s, c]) => `::status[${s}]{color=${c}}`),
);
const line = fc.array(inline, { minLength: 1, maxLength: 5 }).map((parts) => parts.join(" "));
const paragraph = line;
const heading = fc
  .tuple(fc.integer({ min: 1, max: 4 }), title)
  .map(([n, t]) => `${"#".repeat(n)} ${t}`);
const list = (marker: (i: number) => string) =>
  fc
    .array(line, { minLength: 1, maxLength: 4 })
    .map((items) => items.map((t, i) => `${marker(i)}${t}`).join("\n"));
const bullets = list(() => "- ");
const ordered = list((i) => `${String(i + 1)}. `);
const tasks = fc
  .array(fc.tuple(fc.boolean(), words(1, 3)), { minLength: 1, maxLength: 4 })
  .map((items) => items.map(([done, t]) => `- [${done ? "x" : " "}] ${t}`).join("\n"));
const table = fc
  .tuple(fc.integer({ min: 1, max: 3 }), fc.integer({ min: 1, max: 3 }))
  .chain(([cols, rows]) =>
    fc.tuple(
      fc.array(word, { minLength: cols, maxLength: cols }),
      fc.array(fc.array(words(1, 2), { minLength: cols, maxLength: cols }), {
        minLength: rows,
        maxLength: rows,
      }),
    ),
  )
  .map(([head, body]) =>
    [
      `| ${head.join(" | ")} |`,
      `| ${head.map(() => "---").join(" | ")} |`,
      ...body.map((r) => `| ${r.join(" | ")} |`),
    ].join("\n"),
  );
const code = fc
  .tuple(
    fc.constantFrom("", "python", "ts", "mermaid"),
    fc.array(words(1, 4), { minLength: 1, maxLength: 3 }),
  )
  .map(([lang, lines]) => `\`\`\`${lang}\n${lines.join("\n")}\n\`\`\``);
const quote = line.map((t) => `> ${t}`);
const image = fc
  .tuple(word, word)
  .map(([alt, f]) => `![${alt}](/api/v1/pages/p1/attachments/${f}.png)`);
const toc = fc.constant("::toc");
const drawio = fc
  .tuple(
    word,
    fc.option(fc.integer({ min: 1, max: 5 }), { nil: undefined }),
    fc.option(fc.integer({ min: 100, max: 900 }), { nil: undefined }),
  )
  .map(([f, page, height]) => {
    const attrs = [
      page !== undefined ? `page=${String(page)}` : "",
      height !== undefined ? `height=${String(height)}` : "",
    ]
      .filter(Boolean)
      .join(" ");
    return `::drawio[${f}.drawio]${attrs ? `{${attrs}}` : ""}`;
  });
const simpleBlock = fc.oneof(paragraph, heading, bullets, ordered, tasks, code, quote, table);
const panel = fc
  .tuple(
    fc.constantFrom("info", "note", "warning", "tip"),
    fc.array(simpleBlock, { minLength: 1, maxLength: 3 }),
  )
  .map(([kind, body]) => `:::${kind}\n${body.join("\n\n")}\n:::`);
const expand = fc
  .tuple(title, fc.array(simpleBlock, { minLength: 1, maxLength: 2 }))
  .map(([t, body]) => `:::expand{title="${t}"}\n${body.join("\n\n")}\n:::`);
const block = fc.oneof(
  { weight: 3, arbitrary: paragraph },
  heading,
  bullets,
  ordered,
  tasks,
  table,
  code,
  quote,
  image,
  toc,
  drawio,
  panel,
  expand,
  fc.constant("---"),
);
const document = fc
  .array(block, { minLength: 1, maxLength: 8 })
  .map((blocks) => `${blocks.join("\n\n")}\n`);

// ----------------------------------------------------------------- properties
describe("markdown round trip", () => {
  it("canonical Markdown is a fixed point and the document survives the trip", () => {
    fc.assert(
      fc.property(document, (md) => {
        const doc = fromMarkdown(md);
        const md1 = toMarkdown(doc);
        expect(toMarkdown(fromMarkdown(md1))).toBe(md1);
        expect(fromMarkdown(md1)).toEqual(doc);
      }),
      { numRuns: 150 },
    );
  });

  it("keeps every word of the source", () => {
    fc.assert(
      fc.property(document, (md) => {
        const out = canonicalize(md);
        for (const w of md.match(/\b[a-z]{1,8}\b/g) ?? []) expect(out).toContain(w);
      }),
      { numRuns: 60 },
    );
  });
});

// ----------------------------------------------------------------- golden files
const FIXTURES = join(import.meta.dirname, "__fixtures__");
const inputs = readdirSync(FIXTURES).filter(
  (f) => f.endsWith(".md") && !f.endsWith(".expected.md"),
);

describe("golden files", () => {
  it.each(inputs)("%s", (name) => {
    const source = readFileSync(join(FIXTURES, name), "utf8").replace(/\r\n/g, "\n");
    const expected = readFileSync(
      join(FIXTURES, name.replace(/\.md$/, ".expected.md")),
      "utf8",
    ).replace(/\r\n/g, "\n");
    expect(canonicalize(source)).toBe(expected);
    expect(canonicalize(expected)).toBe(expected);
  });
});

describe("directive nodes", () => {
  it("parses wiki directives into their nodes", () => {
    const doc = fromMarkdown(
      ':::warning\nCareful.\n:::\n\n:::expand{title="More info"}\nHidden.\n:::\n\n::toc\n\n::drawio[a.drawio]{page=2}\n\nSee [[Home|start]] ::status[DONE]{color=green}\n',
    );
    const types = (doc.content ?? []).map((n) => n.type);
    expect(types).toEqual(["panel", "expand", "toc", "drawio", "paragraph"]);
    expect(doc.content?.[0]?.attrs).toEqual({ kind: "warning" });
    expect(doc.content?.[1]?.attrs).toEqual({ title: "More info" });
    expect(doc.content?.[3]?.attrs).toMatchObject({ file: "a.drawio", page: "2" });
    const inline = doc.content?.[4]?.content ?? [];
    expect(inline.find((n) => n.type === "wikiLink")?.attrs).toEqual({
      title: "Home",
      label: "start",
    });
    expect(inline.find((n) => n.type === "status")?.attrs).toEqual({
      text: "DONE",
      color: "green",
    });
  });

  it("nests panels and ignores ::: inside code fences", () => {
    const md = ":::info\nOuter\n\n```\n:::\n```\n\n:::tip\nInner\n:::\n:::\n";
    const doc = fromMarkdown(md);
    expect(doc.content).toHaveLength(1);
    const inner = doc.content?.[0]?.content?.map((n) => n.type);
    expect(inner).toEqual(["paragraph", "codeBlock", "panel"]);
    expect(canonicalize(md)).toBe(md);
  });

  it("leaves unknown directives as text", () => {
    expect(canonicalize("::unknown[x]\n")).toContain("unknown");
  });
});
