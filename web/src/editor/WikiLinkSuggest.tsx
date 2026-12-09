import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { Editor } from "@tiptap/react";
import { api, unwrap } from "../api/client";
import styles from "./WikiLinkSuggest.module.css";

interface Trigger {
  query: string;
  from: number;
  to: number;
  top: number;
  left: number;
}

const TRIGGER_RE = /\[\[([^\]\n|]{0,80})$/;

/** Detects `[[` before the caret and returns the query and its document range. */
export function findTrigger(
  textBefore: string,
  caret: number,
): { query: string; from: number } | null {
  const m = TRIGGER_RE.exec(textBefore);
  if (!m) return null;
  return { query: m[1] ?? "", from: caret - m[0].length };
}

/** `[[` search-as-you-type: suggests page titles and inserts a wiki link node. */
export function WikiLinkSuggest({ editor, spaceKey }: { editor: Editor; spaceKey: string }) {
  const [trigger, setTrigger] = useState<Trigger | null>(null);
  const [active, setActive] = useState(0);

  useEffect(() => {
    const update = () => {
      const { state, view } = editor;
      const { from, empty } = state.selection;
      if (!empty || !editor.isEditable) return setTrigger(null);
      const $from = state.selection.$from;
      const textBefore = $from.parent.textBetween(0, $from.parentOffset, undefined, "￼");
      const found = findTrigger(textBefore, from);
      if (!found) return setTrigger(null);
      const coords = view.coordsAtPos(from);
      const box = (view.dom.parentElement ?? view.dom).getBoundingClientRect();
      setTrigger({
        ...found,
        to: from,
        top: coords.bottom - box.top + 4,
        left: coords.left - box.left,
      });
      setActive(0);
    };
    editor.on("transaction", update);
    return () => {
      editor.off("transaction", update);
    };
  }, [editor]);

  const results = useQuery({
    queryKey: ["lookup", spaceKey, trigger?.query ?? ""],
    enabled: trigger !== null,
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/pages/lookup", {
          params: { query: { q: trigger?.query ?? "", space: spaceKey, limit: 8 } },
        }),
      ),
    staleTime: 10_000,
  });
  const items = results.data ?? [];

  const choose = (title: string) => {
    if (!trigger) return;
    editor
      .chain()
      .focus()
      .deleteRange({ from: trigger.from, to: trigger.to })
      .insertWikiLink(title)
      .insertContent(" ")
      .run();
    setTrigger(null);
  };

  useEffect(() => {
    if (!trigger) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "ArrowDown") setActive((i) => Math.min(i + 1, Math.max(items.length - 1, 0)));
      else if (e.key === "ArrowUp") setActive((i) => Math.max(i - 1, 0));
      else if (e.key === "Escape") setTrigger(null);
      else if (e.key === "Enter" || e.key === "Tab") {
        const pick = items[active]?.title ?? (trigger.query.trim() || null);
        if (!pick) return;
        choose(pick);
      } else return;
      e.preventDefault();
      e.stopPropagation();
    };
    const dom = editor.view.dom;
    dom.addEventListener("keydown", onKey, true);
    return () => dom.removeEventListener("keydown", onKey, true);
  });

  if (!trigger) return null;
  return (
    <ul className={styles.menu} style={{ top: trigger.top, left: trigger.left }} role="listbox">
      {items.length === 0 && (
        <li className={styles.empty}>
          {trigger.query ? `Link to “${trigger.query}” (new page)` : "Type a page title…"}
        </li>
      )}
      {items.map((p, i) => (
        <li
          key={p.id}
          role="option"
          aria-selected={i === active}
          className={i === active ? styles.selected : undefined}
          onMouseDown={(e) => {
            e.preventDefault();
            choose(p.title);
          }}
        >
          {p.title} <span className="muted">· {p.space_key}</span>
        </li>
      ))}
    </ul>
  );
}
