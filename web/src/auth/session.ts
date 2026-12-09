/**
 * Token storage for Cognito (sessionStorage) and the refresh hook used by the API
 * middleware. Local auth uses an HttpOnly cookie, so nothing is stored here.
 */
export interface TokenSet {
  idToken: string;
  accessToken: string;
  refreshToken: string | null;
  expiresAt: number; // epoch ms
}

const KEY = "wiki.tokens";
type Refresher = (refreshToken: string) => Promise<TokenSet | null>;
let refresher: Refresher | null = null;
let inflight: Promise<TokenSet | null> | null = null;

export function setRefresher(fn: Refresher | null): void {
  refresher = fn;
}

export function getTokens(): TokenSet | null {
  const raw = sessionStorage.getItem(KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as TokenSet;
  } catch {
    return null;
  }
}

export function setTokens(tokens: TokenSet | null): void {
  if (tokens) sessionStorage.setItem(KEY, JSON.stringify(tokens));
  else sessionStorage.removeItem(KEY);
}

/** `Bearer <token>` for Cognito sessions (refreshing when within 60 s of expiry), else null. */
export async function authHeader(now: number = Date.now()): Promise<string | null> {
  let tokens = getTokens();
  if (!tokens) return null;
  if (tokens.expiresAt - 60_000 < now && tokens.refreshToken && refresher) {
    const refreshToken = tokens.refreshToken;
    inflight ??= refresher(refreshToken).finally(() => {
      inflight = null;
    });
    tokens = await inflight;
    setTokens(tokens);
    if (!tokens) return null;
  }
  return `Bearer ${tokens.idToken}`;
}
