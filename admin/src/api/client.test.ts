import { describe, expect, it, vi } from "vitest";
import { ApiError, createApiClient } from "./client";

const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status });

describe("admin api client", () => {
  it("sends the CSRF header on writes only, with same-origin cookies", async () => {
    const fetch = vi.fn<typeof globalThis.fetch>(async () => json(200, []));
    const api = createApiClient({ fetch });
    await api.getInstitutions("pending");
    await api.decideOutbound("a/b", false);

    const [[readUrl, read], [writeUrl, write]] = fetch.mock.calls;
    expect(readUrl).toBe("/api/v1/admin/institutions?status=pending");
    expect(read?.headers).toEqual({});
    expect(read?.credentials).toBe("same-origin");
    expect(writeUrl).toBe("/api/v1/admin/outbound/a%2Fb/decide");
    expect(write?.headers).toEqual({ "X-Acnet-Admin": "1", "Content-Type": "application/json" });
    expect(write?.body).toBe('{"approve":false}');
  });

  it("surfaces the error code from the envelope", async () => {
    const api = createApiClient({ fetch: async () => json(409, { error: { code: "slug_taken", message: "taken" } }) });
    await expect(api.setInstitutionDomain("1", "maktab1")).rejects.toMatchObject({ status: 409, code: "slug_taken" });
  });

  it("signals an expired session on 401, but not while logging in", async () => {
    const onUnauthorized = vi.fn();
    const api = createApiClient({ onUnauthorized, fetch: async () => json(401, { error: { code: "unauthorized" } }) });
    await expect(api.getSession()).rejects.toBeInstanceOf(ApiError);
    expect(onUnauthorized).not.toHaveBeenCalled();
    await expect(api.getSummary()).rejects.toBeInstanceOf(ApiError);
    expect(onUnauthorized).toHaveBeenCalledOnce();
  });
});
