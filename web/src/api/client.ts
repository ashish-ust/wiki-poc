import createClient, { type Middleware } from "openapi-fetch";
import type { components, paths } from "./schema";
import { authHeader } from "../auth/session";

export type Schemas = components["schemas"];

export const API_BASE = "/api/v1";
const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

/** Adds auth: a bearer token when we have one (Cognito), else the session cookie + CSRF header. */
export const authMiddleware: Middleware = {
  async onRequest({ request }) {
    const header = await authHeader();
    if (header) {
      request.headers.set("Authorization", header);
    } else if (!SAFE_METHODS.has(request.method.toUpperCase())) {
      request.headers.set("X-Requested-With", "wiki");
    }
    return request;
  },
};

export const api = createClient<paths>({
  baseUrl: window.location.origin,
  credentials: "include",
  // Resolve fetch at call time (keeps tests and polyfills working).
  fetch: (request: Request) => globalThis.fetch(request),
});
api.use(authMiddleware);

/** The error body every endpoint returns: {"error": {code, message, details}}. */
export interface ApiErrorBody {
  error?: { code?: string; message?: string; details?: Record<string, unknown> };
  detail?: unknown;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;

  constructor(status: number, body: unknown) {
    const parsed = (body ?? {}) as ApiErrorBody;
    const message =
      parsed.error?.message ??
      (typeof parsed.detail === "string" ? parsed.detail : `Request failed (${String(status)})`);
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = parsed.error?.code ?? "error";
    this.details = parsed.error?.details ?? {};
  }
}

interface FetchResult<T> {
  data?: T;
  error?: unknown;
  response: Response;
}

/** Unwraps an openapi-fetch result: returns data or throws ApiError. */
export async function unwrap<T>(promise: Promise<FetchResult<T>>): Promise<T> {
  const { data, error, response } = await promise;
  if (!response.ok) throw new ApiError(response.status, error);
  return data as T;
}

/** URL for raw attachment bytes (images, PDFs, downloads). */
export function attachmentUrl(pageId: string, name: string, ref?: string): string {
  const base = `${API_BASE}/pages/${encodeURIComponent(pageId)}/attachments/${encodeURIComponent(name)}`;
  return ref ? `${base}?ref=${encodeURIComponent(ref)}` : base;
}
