/** Drop targets in the page tree: before/after a sibling, or inside a page (as last child). */
export type DropMode = "before" | "after" | "inside";

export interface DropTarget {
  mode: DropMode;
  targetId: string;
  parentId: string | null;
}

export interface MoveBody {
  parent_id: string | null;
  before_id: string | null;
  after_id: string | null;
}

export function dropId(t: DropTarget): string {
  return `${t.mode}:${t.targetId}`;
}

/** Turn a drop on `target` into the body for POST /pages/{id}/move; null when it is a no-op. */
export function moveFor(dragged: string, target: DropTarget): MoveBody | null {
  if (dragged === target.targetId) return null;
  if (target.mode === "inside")
    return { parent_id: target.targetId, before_id: null, after_id: null };
  return {
    parent_id: target.parentId,
    before_id: target.mode === "before" ? target.targetId : null,
    after_id: target.mode === "after" ? target.targetId : null,
  };
}
