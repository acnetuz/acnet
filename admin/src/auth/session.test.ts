import { describe, expect, it, vi } from "vitest";
import { createApiClient } from "@/api/client";
import { startSession, takeToken } from "./session";

const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status });
const denied = () => json(401, { error: { code: "unauthorized", message: "no" } });

describe("takeToken", () => {
  it("returns the token and strips it from the URL", () => {
    const replaceState = vi.fn();
    const location = { hash: "#token=abc_-1", pathname: "/", search: "" } as Location;
    expect(takeToken(location, { replaceState } as unknown as History)).toBe("abc_-1");
    expect(replaceState).toHaveBeenCalledWith(null, "", "/");
  });

  it("leaves page routes alone", () => {
    const replaceState = vi.fn();
    const location = { hash: "#/schools", pathname: "/", search: "" } as Location;
    expect(takeToken(location, { replaceState } as unknown as History)).toBeNull();
    expect(replaceState).not.toHaveBeenCalled();
  });
});

describe("startSession", () => {
  it("exchanges a link token for a session", async () => {
    const fetch = vi.fn(async () => json(200, { telegram_id: 7 }));
    await expect(startSession(createApiClient({ fetch }), "t")).resolves.toEqual({ status: "authed", telegramId: 7 });
    expect(fetch).toHaveBeenCalledWith(
      "/api/v1/admin/session",
      expect.objectContaining({ method: "POST", body: JSON.stringify({ token: "t" }) }),
    );
  });

  it("is anonymous without a cookie", async () => {
    const api = createApiClient({ fetch: async () => denied() });
    await expect(startSession(api, null)).resolves.toEqual({ status: "anonymous" });
  });

  it("flags a rejected link, but keeps a still valid cookie", async () => {
    const api = createApiClient({ fetch: async () => denied() });
    await expect(startSession(api, "used")).resolves.toEqual({ status: "anonymous", linkFailed: true });

    const signedIn = createApiClient({
      fetch: async (_url, init) => (init?.method === "POST" ? denied() : json(200, { telegram_id: 7 })),
    });
    await expect(startSession(signedIn, "used")).resolves.toEqual({ status: "authed", telegramId: 7 });
  });

  it("reports a server failure as retryable, not as signed out", async () => {
    const api = createApiClient({ fetch: async () => new Response("bad gateway", { status: 502 }) });
    await expect(startSession(api, null)).resolves.toMatchObject({ status: "error" });
  });
});
