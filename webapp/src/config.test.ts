// @vitest-environment jsdom
import { describe, expect, it, vi } from "vitest";
import { applyBrand, ConfigError, loadPublicConfig } from "./config";
import { publicConfigFromBotconfig } from "./mock/fixtures";

const BASE = "https://acnet.test/api/v1";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

describe("loadPublicConfig", () => {
  it("fetches GET /config under the API base and returns the parsed config", async () => {
    const config = publicConfigFromBotconfig();
    const fetchImpl = vi.fn(async () => jsonResponse(config));

    const result = await loadPublicConfig({ baseUrl: BASE, fetch: fetchImpl });

    expect(fetchImpl).toHaveBeenCalledWith(`${BASE}/config`);
    expect(result.brand.name).toBe(config.brand.name);
    expect(result.default_language).toBe(config.default_language);
  });

  it("throws ConfigError when the server responds with an error status", async () => {
    const fetchImpl = vi.fn(async () => jsonResponse({ detail: "boom" }, 500));
    await expect(loadPublicConfig({ baseUrl: BASE, fetch: fetchImpl })).rejects.toBeInstanceOf(ConfigError);
  });

  it("throws ConfigError when the network request fails", async () => {
    const fetchImpl = vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    });
    await expect(loadPublicConfig({ baseUrl: BASE, fetch: fetchImpl })).rejects.toBeInstanceOf(ConfigError);
  });

  it("rejects a config whose default_language is not among its languages", async () => {
    const config = { ...publicConfigFromBotconfig(), default_language: "fr" };
    const fetchImpl = vi.fn(async () => jsonResponse(config));
    await expect(loadPublicConfig({ baseUrl: BASE, fetch: fetchImpl })).rejects.toBeInstanceOf(ConfigError);
  });
});

describe("applyBrand", () => {
  it("publishes brand colors, fonts and the document title as CSS variables", () => {
    const config = publicConfigFromBotconfig();
    const root = document.createElement("html");

    applyBrand(config, root);

    expect(root.style.getPropertyValue("--c-primary")).toBe(config.brand.colors.primary);
    expect(root.style.getPropertyValue("--c-primary_dark")).toBe(config.brand.colors.primary_dark);
    expect(root.style.getPropertyValue("--font-body")).toContain(config.brand.fonts.body);
    expect(document.title).toBe(config.brand.name);
  });
});
