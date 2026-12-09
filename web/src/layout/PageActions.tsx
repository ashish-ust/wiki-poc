import { useState } from "react";
import { useNavigate } from "react-router";
import { useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "../api/client";
import { keys } from "../api/queries";
import { MoveDialog } from "../components/MoveDialog";
import styles from "./PageActions.module.css";

/** "⋯" menu on a tree row: move (keyboard-friendly alternative to drag) and copy. */
export function PageActions(props: {
  pageId: string;
  title: string;
  spaceKey: string;
  canMove: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [moving, setMoving] = useState(false);
  const client = useQueryClient();
  const navigate = useNavigate();

  const copy = async () => {
    setOpen(false);
    try {
      const result = await unwrap(
        api.POST("/api/v1/pages/{page_id}/copy", {
          params: { path: { page_id: props.pageId } },
          body: { title: `Copy of ${props.title}` },
        }),
      );
      void client.invalidateQueries({ queryKey: keys.treeAll(props.spaceKey) });
      if (result.page) void navigate(`/pages/${result.page.id}`);
    } catch (e) {
      window.alert(e instanceof Error ? e.message : "Copy failed");
    }
  };

  return (
    <span className={styles.wrap}>
      <button
        type="button"
        className={styles.trigger}
        aria-label={`Actions for ${props.title}`}
        onClick={() => setOpen((o) => !o)}
        onPointerDown={(e) => e.stopPropagation()}
      >
        ⋯
      </button>
      {open && (
        <div className={styles.menu} role="menu" onPointerDown={(e) => e.stopPropagation()}>
          {props.canMove && (
            <button
              type="button"
              role="menuitem"
              onClick={() => {
                setOpen(false);
                setMoving(true);
              }}
            >
              Move…
            </button>
          )}
          <button type="button" role="menuitem" onClick={() => void copy()}>
            Copy
          </button>
          <button
            type="button"
            role="menuitem"
            onClick={() => void navigate(`/spaces/${props.spaceKey}/new?parent=${props.pageId}`)}
          >
            Add child page
          </button>
        </div>
      )}
      {moving && (
        <MoveDialog
          pageId={props.pageId}
          spaceKey={props.spaceKey}
          onClose={() => setMoving(false)}
        />
      )}
    </span>
  );
}
