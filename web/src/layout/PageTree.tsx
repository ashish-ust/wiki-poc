import { useState } from "react";
import { DndContext, PointerSensor, useSensor, useSensors, type DragEndEvent } from "@dnd-kit/core";
import { useMovePage, useTree } from "../api/queries";
import { moveFor, type DropTarget } from "./treeDrop";
import { TreeRow } from "./TreeRow";
import styles from "./PageTree.module.css";

interface Props {
  spaceKey: string;
  currentPageId: string | null;
  canEdit: boolean;
}

/** Lazy-loading page tree with drag-and-drop reordering and moving. */
export function PageTree({ spaceKey, currentPageId, canEdit }: Props) {
  const roots = useTree(spaceKey, null);
  const move = useMovePage(spaceKey);
  const [error, setError] = useState<string | null>(null);
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }));

  const onDragEnd = (event: DragEndEvent) => {
    const target = event.over?.data.current as DropTarget | undefined;
    const dragged = String(event.active.id);
    if (!target) return;
    const body = moveFor(dragged, target);
    if (!body) return;
    setError(null);
    move.mutate({ id: dragged, ...body }, { onError: (e) => setError(e.message) });
  };

  if (roots.isLoading) return <div className="muted">Loading pages…</div>;
  if (roots.error) return <div className="error">{roots.error.message}</div>;
  return (
    <DndContext sensors={sensors} onDragEnd={onDragEnd}>
      <ul className={styles.tree} role="tree" aria-label="Pages">
        {(roots.data ?? []).map((node) => (
          <TreeRow
            key={node.id}
            node={node}
            parentId={null}
            spaceKey={spaceKey}
            currentPageId={currentPageId}
            canEdit={canEdit}
            defaultOpen
            isRoot
          />
        ))}
      </ul>
      {error && <div className="error">{error}</div>}
    </DndContext>
  );
}

export function TreeChildren(props: {
  parentId: string;
  spaceKey: string;
  currentPageId: string | null;
  canEdit: boolean;
}) {
  const children = useTree(props.spaceKey, props.parentId);
  if (children.isLoading) return <div className={styles.loading}>…</div>;
  return (
    <ul className={styles.tree} role="group">
      {(children.data ?? []).map((node) => (
        <TreeRow
          key={node.id}
          node={node}
          parentId={props.parentId}
          spaceKey={props.spaceKey}
          currentPageId={props.currentPageId}
          canEdit={props.canEdit}
        />
      ))}
    </ul>
  );
}
