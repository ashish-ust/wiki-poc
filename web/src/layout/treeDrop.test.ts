import { moveFor } from "./treeDrop";

describe("moveFor", () => {
  it("maps drop positions to the move API", () => {
    expect(moveFor("a", { mode: "inside", targetId: "b", parentId: "root" })).toEqual({
      parent_id: "b",
      before_id: null,
      after_id: null,
    });
    expect(moveFor("a", { mode: "before", targetId: "b", parentId: "p" })).toEqual({
      parent_id: "p",
      before_id: "b",
      after_id: null,
    });
    expect(moveFor("a", { mode: "after", targetId: "b", parentId: null })).toEqual({
      parent_id: null,
      before_id: null,
      after_id: "b",
    });
  });

  it("ignores drops on the dragged page itself", () => {
    expect(moveFor("a", { mode: "inside", targetId: "a", parentId: null })).toBeNull();
  });
});
