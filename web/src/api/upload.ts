import { ApiError, API_BASE, api, unwrap, type Schemas } from "./client";
import { authHeader } from "../auth/session";

async function headers(): Promise<Record<string, string>> {
  const header = await authHeader();
  return header ? { Authorization: header } : { "X-Requested-With": "wiki" };
}

/**
 * Upload an attachment. On AWS the API hands out a presigned S3 URL (bytes skip the
 * Lambda); locally presign returns null and we post multipart to the API.
 */
export async function uploadAttachment(
  pageId: string,
  file: File,
): Promise<Schemas["AttachmentView"]> {
  const presigned = await unwrap(
    api.POST("/api/v1/pages/{page_id}/attachments/presign", {
      params: { path: { page_id: pageId } },
      body: { name: file.name, size: file.size, content_type: file.type || null },
    }),
  );
  if (presigned) {
    await sendPresigned(presigned, file);
    return unwrap(
      api.POST("/api/v1/pages/{page_id}/attachments/{name}/complete", {
        params: { path: { page_id: pageId, name: file.name } },
      }),
    );
  }
  const form = new FormData();
  form.append("file", file, file.name);
  const response = await fetch(`${API_BASE}/pages/${encodeURIComponent(pageId)}/attachments`, {
    method: "POST",
    body: form,
    credentials: "include",
    headers: await headers(),
  });
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, body);
  return body as Schemas["AttachmentView"];
}

async function sendPresigned(p: Schemas["PresignedUpload"], file: File): Promise<void> {
  let response: Response;
  if (p.method.toUpperCase() === "POST") {
    const form = new FormData();
    for (const [k, v] of Object.entries(p.fields ?? {})) form.append(k, v);
    form.append("file", file);
    response = await fetch(p.url, { method: "POST", body: form });
  } else {
    const extra: Record<string, string> = {};
    for (const [k, v] of Object.entries(p.headers ?? {})) extra[k] = v;
    response = await fetch(p.url, { method: "PUT", body: file, headers: extra });
  }
  if (!response.ok) throw new ApiError(response.status, { detail: "Upload to storage failed" });
}

/** Import a zip or Markdown file into a space. */
export async function importIntoSpace(
  spaceKey: string,
  file: File,
  prefix = "",
): Promise<Schemas["ImportResult"]> {
  const form = new FormData();
  form.append("file", file, file.name);
  form.append("prefix", prefix);
  const response = await fetch(`${API_BASE}/spaces/${encodeURIComponent(spaceKey)}/import`, {
    method: "POST",
    body: form,
    credentials: "include",
    headers: await headers(),
  });
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, body);
  return body as Schemas["ImportResult"];
}

/** Download a binary endpoint (zip exports) with auth and save it. */
export async function downloadFile(path: string, filename: string): Promise<void> {
  const response = await fetch(path, { credentials: "include", headers: await headers() });
  if (!response.ok) throw new ApiError(response.status, await response.json().catch(() => null));
  const url = URL.createObjectURL(await response.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}
