import { setTokens, type TokenSet } from "./session";

/** Cognito managed login with the authorization-code + PKCE flow (no client secret). */
const VERIFIER_KEY = "wiki.pkce.verifier";
const STATE_KEY = "wiki.pkce.state";
const RETURN_KEY = "wiki.pkce.return";
export const SCOPES = "openid email profile";

function base64url(bytes: Uint8Array): string {
  let text = "";
  for (const b of bytes) text += String.fromCharCode(b);
  return btoa(text).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function randomString(size = 32): string {
  return base64url(crypto.getRandomValues(new Uint8Array(size)));
}

export async function challengeFor(verifier: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier));
  return base64url(new Uint8Array(digest));
}

export function redirectUri(): string {
  return `${window.location.origin}/auth/callback`;
}

export async function authorizeUrl(
  domain: string,
  clientId: string,
  returnTo: string,
): Promise<string> {
  const verifier = randomString(48);
  const state = randomString(16);
  sessionStorage.setItem(VERIFIER_KEY, verifier);
  sessionStorage.setItem(STATE_KEY, state);
  sessionStorage.setItem(RETURN_KEY, returnTo);
  const params = new URLSearchParams({
    response_type: "code",
    client_id: clientId,
    redirect_uri: redirectUri(),
    scope: SCOPES,
    state,
    code_challenge_method: "S256",
    code_challenge: await challengeFor(verifier),
  });
  return `${domain}/oauth2/authorize?${params.toString()}`;
}

interface TokenResponse {
  id_token: string;
  access_token: string;
  refresh_token?: string;
  expires_in: number;
}

async function tokenRequest(domain: string, body: Record<string, string>): Promise<TokenSet> {
  const response = await fetch(`${domain}/oauth2/token`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams(body).toString(),
  });
  if (!response.ok) throw new Error(`Sign-in failed (${String(response.status)})`);
  const data = (await response.json()) as TokenResponse;
  return {
    idToken: data.id_token,
    accessToken: data.access_token,
    refreshToken: data.refresh_token ?? body.refresh_token ?? null,
    expiresAt: Date.now() + data.expires_in * 1000,
  };
}

/** Handle /auth/callback: check state, exchange the code, store tokens, return the next path. */
export async function completeLogin(
  domain: string,
  clientId: string,
  search: string,
): Promise<string> {
  const params = new URLSearchParams(search);
  const error = params.get("error_description") ?? params.get("error");
  if (error) throw new Error(error);
  const code = params.get("code");
  const state = params.get("state");
  const verifier = sessionStorage.getItem(VERIFIER_KEY);
  if (!code || !verifier || state !== sessionStorage.getItem(STATE_KEY)) {
    throw new Error("The sign-in response did not match this browser session. Try again.");
  }
  const tokens = await tokenRequest(domain, {
    grant_type: "authorization_code",
    client_id: clientId,
    code,
    redirect_uri: redirectUri(),
    code_verifier: verifier,
  });
  setTokens(tokens);
  const next = sessionStorage.getItem(RETURN_KEY) ?? "/";
  sessionStorage.removeItem(VERIFIER_KEY);
  sessionStorage.removeItem(STATE_KEY);
  sessionStorage.removeItem(RETURN_KEY);
  return next.startsWith("/") && !next.startsWith("//") ? next : "/";
}

export function refreshWith(domain: string, clientId: string) {
  return async (refreshToken: string): Promise<TokenSet | null> => {
    try {
      return await tokenRequest(domain, {
        grant_type: "refresh_token",
        client_id: clientId,
        refresh_token: refreshToken,
      });
    } catch {
      return null;
    }
  };
}

export function logoutUrl(domain: string, clientId: string): string {
  const params = new URLSearchParams({
    client_id: clientId,
    logout_uri: `${window.location.origin}/`,
  });
  return `${domain}/logout?${params.toString()}`;
}
