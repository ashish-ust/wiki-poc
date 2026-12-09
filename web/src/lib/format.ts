export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString();
}

export function formatBytes(size: number): string {
  if (size < 1024) return `${String(size)} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
}

/** `user:abc` / `agent:bot` → readable actor label. */
export function actorLabel(actor: string): string {
  const [kind, id] = actor.split(":", 2);
  if (kind === "agent") return `🤖 ${id ?? actor}`;
  return id ?? actor;
}
