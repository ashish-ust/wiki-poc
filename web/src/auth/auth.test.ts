import { mergeConfig, normalizeDomain } from "./config";
import { authHeader, setRefresher, setTokens } from "./session";
import { challengeFor, completeLogin, authorizeUrl } from "./cognito";

const apiConfig = {
  auth: "local",
  cognito_domain: null,
  cognito_client_id: null,
  models: ["extractive", "haiku"],
  default_model: "extractive",
  max_attachment_mb: 50,
};

describe("config", () => {
  it("falls back to the API config locally", () => {
    expect(mergeConfig(null, apiConfig)).toEqual({
      auth: "local",
      cognitoDomain: null,
      cognitoClientId: null,
      models: ["extractive", "haiku"],
      defaultModel: "extractive",
      maxAttachmentMb: 50,
    });
  });

  it("lets /config.json switch to Cognito", () => {
    const cfg = mergeConfig(
      {
        auth: "cognito",
        cognitoDomain: "wiki.auth.ap-south-1.amazoncognito.com",
        cognitoClientId: "abc",
      },
      apiConfig,
    );
    expect(cfg.auth).toBe("cognito");
    expect(cfg.cognitoDomain).toBe("https://wiki.auth.ap-south-1.amazoncognito.com");
    expect(cfg.models).toEqual(["extractive", "haiku"]);
    expect(normalizeDomain("https://x.example/")).toBe("https://x.example");
  });
});

describe("session tokens", () => {
  afterEach(() => setRefresher(null));

  it("refreshes tokens that are about to expire", async () => {
    setTokens({
      idToken: "old",
      accessToken: "a",
      refreshToken: "r",
      expiresAt: Date.now() + 1_000,
    });
    const refresher = vi.fn(() =>
      Promise.resolve({
        idToken: "new",
        accessToken: "b",
        refreshToken: "r",
        expiresAt: Date.now() + 3_600_000,
      }),
    );
    setRefresher(refresher);
    expect(await authHeader()).toBe("Bearer new");
    expect(refresher).toHaveBeenCalledWith("r");
    expect(await authHeader()).toBe("Bearer new");
    expect(refresher).toHaveBeenCalledTimes(1);
  });

  it("returns null without tokens", async () => {
    expect(await authHeader()).toBeNull();
  });
});

describe("cognito PKCE", () => {
  it("computes the RFC 7636 S256 challenge", async () => {
    expect(await challengeFor("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk")).toBe(
      "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM",
    );
  });

  it("builds the authorize URL and rejects a mismatched state", async () => {
    const url = new URL(await authorizeUrl("https://auth.example", "client", "/pages/x"));
    expect(url.pathname).toBe("/oauth2/authorize");
    expect(url.searchParams.get("code_challenge_method")).toBe("S256");
    expect(url.searchParams.get("redirect_uri")).toBe(`${window.location.origin}/auth/callback`);
    await expect(
      completeLogin("https://auth.example", "client", "?code=c&state=wrong"),
    ).rejects.toThrow(/did not match/);
  });

  it("exchanges the code and returns the saved path", async () => {
    const url = new URL(await authorizeUrl("https://auth.example", "client", "/pages/x"));
    const state = url.searchParams.get("state") ?? "";
    const fetchMock = vi.fn((_input: RequestInfo | URL, _init?: RequestInit) =>
      Promise.resolve(
        Response.json({
          id_token: "id",
          access_token: "acc",
          refresh_token: "ref",
          expires_in: 3600,
        }),
      ),
    );
    vi.stubGlobal("fetch", fetchMock);
    try {
      expect(
        await completeLogin("https://auth.example", "client", `?code=abc&state=${state}`),
      ).toBe("/pages/x");
      const body = fetchMock.mock.calls[0]?.[1]?.body as string;
      expect(body).toContain("grant_type=authorization_code");
      expect(body).toContain("code_verifier=");
      expect(await authHeader()).toBe("Bearer id");
    } finally {
      vi.unstubAllGlobals();
    }
  });
});
