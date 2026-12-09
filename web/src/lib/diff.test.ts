import { hasChanges, sideBySide } from "./diff";

describe("sideBySide", () => {
  it("pairs removed and added lines", () => {
    const rows = sideBySide("a\nb\nc\n", "a\nB\nc\nd\n");
    expect(rows.map((r) => [r.left.kind, r.right.kind])).toEqual([
      ["same", "same"],
      ["removed", "added"],
      ["same", "same"],
      ["empty", "added"],
    ]);
    expect(rows[1]?.left.text).toBe("b");
    expect(rows[1]?.right.text).toBe("B");
    expect(rows[3]?.right.line).toBe(4);
    expect(hasChanges(rows)).toBe(true);
  });

  it("reports no changes for equal text", () => {
    expect(hasChanges(sideBySide("x\ny", "x\ny\n"))).toBe(false);
  });
});
