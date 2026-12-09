import type { AnyExtension } from "@tiptap/core";
import StarterKit from "@tiptap/starter-kit";
import { TaskItem, TaskList } from "@tiptap/extension-list";
import Image from "@tiptap/extension-image";
import { Markdown } from "@tiptap/markdown";
import { Marked } from "marked";
import { Panel } from "./extensions/panel";
import { Expand } from "./extensions/expand";
import { Status } from "./extensions/status";
import { Toc } from "./extensions/toc";
import { Drawio } from "./extensions/drawio";
import { WikiLink } from "./extensions/wikiLink";
import { CodeBlock } from "./extensions/codeBlock";
import { tableExtensions } from "./extensions/table";
import { HeadingIds } from "./extensions/headingIds";

/** Node/mark extensions that define the wiki's document schema (no Markdown extension). */
export function schemaExtensions(): AnyExtension[] {
  return [
    StarterKit.configure({
      codeBlock: false,
      underline: false,
      link: { openOnClick: false, autolink: true, HTMLAttributes: { rel: "noopener noreferrer" } },
      heading: { levels: [1, 2, 3, 4, 5, 6] },
    }),
    ...tableExtensions,
    TaskList,
    TaskItem.configure({ nested: true }),
    Image.configure({ inline: false, allowBase64: false }),
    CodeBlock,
    Panel,
    Expand,
    Status,
    Toc,
    Drawio,
    WikiLink,
    HeadingIds,
  ];
}

/** A fresh marked instance per editor so custom tokenizers are not registered globally twice. */
export function markdownExtension(): AnyExtension {
  return Markdown.configure({
    marked: new Marked() as never,
    indentation: { style: "space", size: 2 },
  });
}

export function editorExtensions(extra: AnyExtension[] = []): AnyExtension[] {
  return [...schemaExtensions(), markdownExtension(), ...extra];
}
