import { ApiError, authMiddleware, unwrap } from "./client";
import { setTokens } from "../auth/session";

type OnRequest = NonNullable<typeof authMiddleware.onRequest>;
const run = async (method: string) => {
  const request = new Request("http://localhost/api/v1/spaces", { method });
  const onRequest = authMiddleware.onRequest as OnRequest;
  const out = await onRequest({ request } as Parameters<OnRequest>[0]);
  return out as Request;
};

describe("authMiddleware", () => {
  it("adds the CSRF header to cookie-authenticated writes only", async () => {
    expect((await run("POST")).headers.get("X-Requested-With")).toBe("wiki");
    expect((await run("GET")).headers.get("X-Requested-With")).toBeNull();
    expect((await run("GET")).headers.get("Authorization")).toBeNull();
  });

  it("sends the Cognito ID token as a bearer token", async () => {
    setTokens({
      idToken: "id-1",
      accessToken: "acc",
      refreshToken: null,
      expiresAt: Date.now() + 3_600_000,
    });
    const req = await run("PUT");
    expect(req.headers.get("Authorization")).toBe("Bearer id-1");
    expect(req.headers.get("X-Requested-With")).toBeNull();
  });
});

describe("unwrap", () => {
  it("returns data or throws ApiError with the API error body", async () => {
    await expect(
      unwrap(Promise.resolve({ data: 1, response: new Response(null, { status: 200 }) })),
    ).resolves.toBe(1);
    const failing = unwrap(
      Promise.resolve({
        error: { error: { code: "conflict", message: "stale", details: { current_version: 3 } } },
        response: new Response(null, { status: 409 }),
      }),
    );
    await expect(failing).rejects.toBeInstanceOf(ApiError);
    await failing.catch((e: unknown) => {
      const err = e as ApiError;
      expect(err.status).toBe(409);
      expect(err.code).toBe("conflict");
      expect(err.message).toBe("stale");
      expect(err.details.current_version).toBe(3);
    });
  });
});
