import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, unwrap } from "../api/client";
import { useMovePage } from "../api/queries";
import { Modal } from "./Modal";

/** Move a page under another parent (keyboard-accessible alternative to drag-and-drop). */
export function MoveDialog({
  pageId,
  spaceKey,
  onClose,
}: {
  pageId: string;
  spaceKey: string;
  onClose: () => void;
}) {
  const [q, setQ] = useState("");
  const [parent, setParent] = useState<string | null>(null);
  const move = useMovePage(spaceKey);
  const pages = useQuery({
    queryKey: ["lookup", spaceKey, q, "move"],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/pages/lookup", { params: { query: { q, space: spaceKey, limit: 20 } } }),
      ),
  });
  return (
    <Modal title="Move page" onClose={onClose}>
      <div className="stack">
        <input
          placeholder="Find the new parent page"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          autoFocus
        />
        <div style={{ maxHeight: 260, overflow: "auto" }}>
          {(pages.data ?? [])
            .filter((p) => p.id !== pageId)
            .map((p) => (
              <label key={p.id} className="row" style={{ padding: 4 }}>
                <input
                  type="radio"
                  name="parent"
                  checked={parent === p.id}
                  onChange={() => setParent(p.id)}
                />
                {p.title}
              </label>
            ))}
        </div>
        {move.error && <div className="error">{move.error.message}</div>}
        <div className="row">
          <span style={{ flex: 1 }} />
          <button type="button" onClick={onClose}>
            Cancel
          </button>
          <button
            type="button"
            className="primary"
            disabled={!parent || move.isPending}
            onClick={() => move.mutate({ id: pageId, parent_id: parent }, { onSuccess: onClose })}
          >
            Move here
          </button>
        </div>
      </div>
    </Modal>
  );
}
