import { api, unwrap } from "../api/client";

export interface AppConfig {
  auth: "local" | "cognito";
  cognitoDomain: string | null;
  cognitoClientId: string | null;
  models: string[];
  defaultModel: string;
  maxAttachmentMb: number;
}

/** Shape of /config.json, written by `make deploy-web` on AWS. Every field is optional. */
export interface StaticConfig {
  auth?: string;
  cognitoDomain?: string;
  cognitoClientId?: string;
  models?: string[];
  defaultModel?: string;
}

export function normalizeDomain(domain: string | null | undefined): string | null {
  if (!domain) return null;
  const trimmed = domain.trim().replace(/\/+$/, "");
  return /^https?:\/\//.test(trimmed) ? trimmed : `https://${trimmed}`;
}

/** Merge the static deploy config with the API's own config. Static values win. */
export function mergeConfig(
  staticConfig: StaticConfig | null,
  apiConfig: {
    auth: string;
    cognito_domain?: string | null;
    cognito_client_id?: string | null;
    models: string[];
    default_model: string;
    max_attachment_mb: number;
  } | null,
): AppConfig {
  const auth = staticConfig?.auth ?? apiConfig?.auth ?? "local";
  return {
    auth: auth === "cognito" ? "cognito" : "local",
    cognitoDomain: normalizeDomain(staticConfig?.cognitoDomain ?? apiConfig?.cognito_domain),
    cognitoClientId: staticConfig?.cognitoClientId ?? apiConfig?.cognito_client_id ?? null,
    models: staticConfig?.models ?? apiConfig?.models ?? [],
    defaultModel: staticConfig?.defaultModel ?? apiConfig?.default_model ?? "",
    maxAttachmentMb: apiConfig?.max_attachment_mb ?? 50,
  };
}

async function loadStatic(): Promise<StaticConfig | null> {
  try {
    const response = await fetch("/config.json", { cache: "no-store" });
    if (!response.ok) return null;
    const type = response.headers.get("content-type") ?? "";
    if (!type.includes("json")) return null; // the SPA fallback served index.html
    return (await response.json()) as StaticConfig;
  } catch {
    return null;
  }
}

export async function loadConfig(): Promise<AppConfig> {
  const staticConfig = await loadStatic();
  const apiConfig = await unwrap(api.GET("/api/v1/config")).catch(() => null);
  return mergeConfig(staticConfig, apiConfig);
}
