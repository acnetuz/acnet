import type { PublicConfig } from "./api/types";

export class ConfigError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ConfigError";
  }
}

export type LoadConfigOptions = { baseUrl: string; fetch?: typeof fetch };

/** Loads the public brand/limits config served by GET /api/v1/config (no auth). */
export async function loadPublicConfig({ baseUrl, fetch: fetchImpl = fetch }: LoadConfigOptions): Promise<PublicConfig> {
  let res: Response;
  try {
    res = await fetchImpl(`${baseUrl}/config`);
  } catch {
    throw new ConfigError("network");
  }
  if (!res.ok) throw new ConfigError(`HTTP ${res.status}`);
  let body: unknown;
  try {
    body = await res.json();
  } catch {
    throw new ConfigError("invalid json");
  }
  assertPublicConfig(body);
  return body;
}

function assertPublicConfig(value: unknown): asserts value is PublicConfig {
  const c = value as Partial<PublicConfig> | null;
  const valid =
    !!c &&
    typeof c.brand?.name === "string" &&
    typeof c.brand.colors === "object" &&
    typeof c.brand.fonts === "object" &&
    Array.isArray(c.languages) &&
    c.languages.length > 0 &&
    typeof c.default_language === "string" &&
    c.languages.includes(c.default_language) &&
    typeof c.providers === "object" &&
    typeof c.limits === "object";
  if (!valid) throw new ConfigError("invalid config shape");
}

/** Publishes brand colors, body font and the document title from config, so no brand value lives in CSS. */
export function applyBrand(config: PublicConfig, root: HTMLElement = document.documentElement): void {
  for (const [name, value] of Object.entries(config.brand.colors)) {
    root.style.setProperty(`--c-${name}`, value);
  }
  root.style.setProperty("--font-body", `"${config.brand.fonts.body}", sans-serif`);
  document.title = config.brand.name;
}
