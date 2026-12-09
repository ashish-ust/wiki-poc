import { diffLines } from "diff";

export type CellKind = "same" | "removed" | "added" | "empty";

export interface DiffRow {
  left: { text: string; kind: CellKind; line: number | null };
  right: { text: string; kind: CellKind; line: number | null };
}

function lines(value: string): string[] {
  const parts = value.split("\n");
  if (parts.length && parts[parts.length - 1] === "") parts.pop();
  return parts;
}

/** Side-by-side line diff: removed lines on the left pair up with added lines on the right. */
export function sideBySide(before: string, after: string): DiffRow[] {
  const rows: DiffRow[] = [];
  let l = 1;
  let r = 1;
  const changes = diffLines(
    before.endsWith("\n") ? before : `${before}\n`,
    after.endsWith("\n") ? after : `${after}\n`,
  );
  for (let i = 0; i < changes.length; i++) {
    const change = changes[i];
    if (!change) continue;
    if (!change.added && !change.removed) {
      for (const text of lines(change.value)) {
        rows.push({
          left: { text, kind: "same", line: l++ },
          right: { text, kind: "same", line: r++ },
        });
      }
      continue;
    }
    let removed: string[] = [];
    let added: string[] = [];
    if (change.removed) {
      removed = lines(change.value);
      const next = changes[i + 1];
      if (next?.added) {
        added = lines(next.value);
        i++;
      }
    } else {
      added = lines(change.value);
    }
    const n = Math.max(removed.length, added.length);
    for (let k = 0; k < n; k++) {
      const a = removed[k];
      const b = added[k];
      rows.push({
        left:
          a === undefined
            ? { text: "", kind: "empty", line: null }
            : { text: a, kind: "removed", line: l++ },
        right:
          b === undefined
            ? { text: "", kind: "empty", line: null }
            : { text: b, kind: "added", line: r++ },
      });
    }
  }
  return rows;
}

export function hasChanges(rows: DiffRow[]): boolean {
  return rows.some((row) => row.left.kind !== "same");
}
