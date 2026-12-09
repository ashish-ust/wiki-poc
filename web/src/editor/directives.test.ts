import { matchContainer, parseAttrs, serializeAttrs } from "./directives";

describe("directive attributes", () => {
  it("parses like app/core/markdown.py::parse_attrs", () => {
    expect(parseAttrs('{title="Two words" open=1}')).toEqual({ title: "Two words", open: "1" });
    expect(parseAttrs(null)).toEqual({});
  });

  it("round-trips through serializeAttrs", () => {
    const attrs = { title: 'He said "hi"', page: "2", empty: "" };
    expect(serializeAttrs(attrs)).toBe("{title=\"He said 'hi'\" page=2}");
    expect(parseAttrs(serializeAttrs({ a: "x y", b: "z" }))).toEqual({ a: "x y", b: "z" });
    expect(serializeAttrs({})).toBe("");
  });
});

describe("matchContainer", () => {
  it("matches nested containers", () => {
    const m = matchContainer(":::info\nA\n:::tip\nB\n:::\n:::\nafter", ["info", "tip"]);
    expect(m?.kind).toBe("info");
    expect(m?.body).toBe("A\n:::tip\nB\n:::");
    expect(m?.raw.endsWith(":::\n")).toBe(true);
  });

  it("requires a closing fence and a known kind", () => {
    expect(matchContainer(":::info\nno end", ["info"])).toBeNull();
    expect(matchContainer(":::other\nx\n:::", ["info"])).toBeNull();
  });
});
