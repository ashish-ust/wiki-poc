import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "./client";

/** Query keys in one place so mutations can invalidate precisely. */
export const keys = {
  spaces: ["spaces"] as const,
  space: (key: string) => ["space", key] as const,
  tree: (key: string, parent: string | null) => ["tree", key, parent] as const,
  treeAll: (key: string) => ["tree", key] as const,
  page: (id: string, version?: number) => ["page", id, version ?? "live"] as const,
  pageAll: (id: string) => ["page", id] as const,
  versions: (id: string) => ["versions", id] as const,
  attachments: (id: string) => ["attachments", id] as const,
  comments: (id: string) => ["comments", id] as const,
  backlinks: (id: string) => ["backlinks", id] as const,
  drafts: (id: string) => ["drafts", id] as const,
  members: (key: string) => ["members", key] as const,
  templates: (key: string) => ["templates", key] as const,
  labels: ["labels"] as const,
  tokens: ["tokens"] as const,
  users: ["users"] as const,
  recent: (space?: string) => ["recent", space ?? "all"] as const,
};

export function useSpaces(includeArchived = false) {
  return useQuery({
    queryKey: [...keys.spaces, includeArchived],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/spaces", { params: { query: { include_archived: includeArchived } } }),
      ),
  });
}

export function useSpace(key: string | undefined) {
  return useQuery({
    queryKey: keys.space(key ?? ""),
    enabled: Boolean(key),
    queryFn: () =>
      unwrap(api.GET("/api/v1/spaces/{key}", { params: { path: { key: key ?? "" } } })),
  });
}

export function useTree(spaceKey: string, parentId: string | null, enabled = true) {
  return useQuery({
    queryKey: keys.tree(spaceKey, parentId),
    enabled,
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/spaces/{key}/tree", {
          params: { path: { key: spaceKey }, query: { parent_id: parentId, depth: 1 } },
        }),
      ),
  });
}

export function usePage(id: string | undefined, version?: number) {
  return useQuery({
    queryKey: keys.page(id ?? "", version),
    enabled: Boolean(id),
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/pages/{page_id}", {
          params: { path: { page_id: id ?? "" }, query: { version: version ?? null } },
        }),
      ),
  });
}

export function useVersions(id: string) {
  return useQuery({
    queryKey: keys.versions(id),
    queryFn: () =>
      unwrap(api.GET("/api/v1/pages/{page_id}/versions", { params: { path: { page_id: id } } })),
  });
}

export function useAttachments(id: string) {
  return useQuery({
    queryKey: keys.attachments(id),
    queryFn: () =>
      unwrap(api.GET("/api/v1/pages/{page_id}/attachments", { params: { path: { page_id: id } } })),
  });
}

export function useComments(id: string) {
  return useQuery({
    queryKey: keys.comments(id),
    queryFn: () =>
      unwrap(api.GET("/api/v1/pages/{page_id}/comments", { params: { path: { page_id: id } } })),
  });
}

export function useBacklinks(id: string) {
  return useQuery({
    queryKey: keys.backlinks(id),
    queryFn: () =>
      unwrap(api.GET("/api/v1/pages/{page_id}/backlinks", { params: { path: { page_id: id } } })),
  });
}

export function useTemplates(spaceKey: string) {
  return useQuery({
    queryKey: keys.templates(spaceKey),
    enabled: Boolean(spaceKey),
    queryFn: () =>
      unwrap(api.GET("/api/v1/spaces/{key}/templates", { params: { path: { key: spaceKey } } })),
  });
}

/** Invalidate everything a page write can affect. */
export function useInvalidatePage() {
  const client = useQueryClient();
  return (pageId: string, spaceKey?: string) => {
    void client.invalidateQueries({ queryKey: keys.pageAll(pageId) });
    void client.invalidateQueries({ queryKey: keys.versions(pageId) });
    void client.invalidateQueries({ queryKey: keys.drafts(pageId) });
    void client.invalidateQueries({ queryKey: ["recent"] });
    if (spaceKey) void client.invalidateQueries({ queryKey: keys.treeAll(spaceKey) });
  };
}

export function useMovePage(spaceKey: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (v: {
      id: string;
      parent_id: string | null;
      before_id?: string | null;
      after_id?: string | null;
    }) =>
      unwrap(
        api.POST("/api/v1/pages/{page_id}/move", {
          params: { path: { page_id: v.id } },
          body: {
            parent_id: v.parent_id,
            before_id: v.before_id ?? null,
            after_id: v.after_id ?? null,
          },
        }),
      ),
    onSettled: () => client.invalidateQueries({ queryKey: keys.treeAll(spaceKey) }),
  });
}
