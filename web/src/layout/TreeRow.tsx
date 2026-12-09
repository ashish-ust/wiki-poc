import { useState } from "react";
import { Link } from "react-router";
import { useDraggable, useDroppable } from "@dnd-kit/core";
import type { Schemas } from "../api/client";
import { TreeChildren } from "./PageTree";
import { PageActions } from "./PageActions";
import { dropId, type DropMode, type DropTarget } from "./treeDrop";
import styles from "./PageTree.module.css";
import { cx } from "../lib/cx";

interface Props {
  node: Schemas["TreeNode"];
  parentId: string | null;
  spaceKey: string;
  currentPageId: string | null;
  canEdit: boolean;
  defaultOpen?: boolean;
  isRoot?: boolean;
}

function DropZone({ target, className }: { target: DropTarget; className: string | undefined }) {
  const { setNodeRef, isOver } = useDroppable({ id: dropId(target), data: target });
  return <div ref={setNodeRef} className={cx(className, isOver && styles.over)} />;
}

export function TreeRow({
  node,
  parentId,
  spaceKey,
  currentPageId,
  canEdit,
  defaultOpen,
  isRoot,
}: Props) {
  const [open, setOpen] = useState(Boolean(defaultOpen));
  const drag = useDraggable({ id: node.id, disabled: !canEdit || Boolean(isRoot) });
  const target = (mode: DropMode): DropTarget => ({ mode, targetId: node.id, parentId });
  const inside = useDroppable({
    id: dropId(target("inside")),
    data: target("inside"),
    disabled: !canEdit,
  });
  const active = node.id === currentPageId;

  return (
    <li role="treeitem" aria-expanded={node.has_children ? open : undefined} aria-selected={active}>
      {canEdit && !isRoot && <DropZone target={target("before")} className={styles.gap} />}
      <div
        ref={(el) => {
          drag.setNodeRef(el);
          inside.setNodeRef(el);
        }}
        className={cx(
          styles.row,
          active && styles.active,
          inside.isOver && styles.overRow,
          drag.isDragging && styles.dragging,
        )}
        {...drag.attributes}
        {...drag.listeners}
      >
        <button
          type="button"
          className={styles.toggle}
          aria-label={open ? "Collapse" : "Expand"}
          onClick={() => setOpen((o) => !o)}
          style={{ visibility: node.has_children ? "visible" : "hidden" }}
        >
          {open ? "▾" : "▸"}
        </button>
        <Link to={`/pages/${node.id}`} className={styles.link} title={node.title}>
          {node.title}
        </Link>
        {canEdit && (
          <PageActions pageId={node.id} title={node.title} spaceKey={spaceKey} canMove={!isRoot} />
        )}
      </div>
      {canEdit && !isRoot && <DropZone target={target("after")} className={styles.gap} />}
      {open && node.has_children && (
        <TreeChildren
          parentId={node.id}
          spaceKey={spaceKey}
          currentPageId={currentPageId}
          canEdit={canEdit}
        />
      )}
    </li>
  );
}
