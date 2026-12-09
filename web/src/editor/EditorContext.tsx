import { createContext, useContext } from "react";

export interface WikiEditorContextValue {
  pageId: string | null;
  spaceKey: string | null;
}

export const WikiEditorContext = createContext<WikiEditorContextValue>({
  pageId: null,
  spaceKey: null,
});

export function useWikiEditor(): WikiEditorContextValue {
  return useContext(WikiEditorContext);
}
