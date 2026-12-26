import { vi, type Mock } from "vitest";
import type { ApiClient } from "@/api/client";
import type { Me, PublicConfig } from "@/api/types";
import { createTranslator } from "@/i18n";

export const config: PublicConfig = {
  brand: {
    name: "acnet.uz",
    short_name: "acnet",
    root_domain: "acnet.uz",
    site_url: "https://acnet.uz",
    app_url: "https://app.acnet.uz",
    mx_host: "mx.acnet.uz",
    bot_username: "acnetuz_bot",
    support_email: "legal@acnet.uz",
    legal_email: "legal@acnet.uz",
    colors: { primary: "#004C84", primary_dark: "#00365E", accent: "#C4E6FF", bg: "#FFFFFF", surface: "#F3F8FC", ink: "#0F1E2E", muted: "#56677A", danger: "#B42318" },
    fonts: { heading: "Libertinus Serif", body: "Inter" },
  },
  languages: ["uz", "ru", "en", "kaa", "tg", "kk", "ky"],
  default_language: "uz",
  providers: {
    emis: { enabled: true, title: "EMIS" },
    kundalik: { enabled: true, title: "Kundalik" },
    hemis: { enabled: true, title: "HEMIS" },
  },
  limits: {
    inbound_max_bytes: 20_000_000,
    outbound_max_bytes: 20_000_000,
    outbound_max_files: 10,
    custom_mailboxes_per_user: 5,
  },
};

export const me: Me = {
  id: "u1",
  telegram_id: 42,
  locale: "en",
  verified: true,
  provider: "emis",
  original_name: { first: "Ali", last: "Karimov" },
  display_name: { first: "Ali", last: "Karimov" },
  institution: { id: "i1", name: "School 200", provider: "emis", status: "active", domain: "200maktab.acnet.uz" },
};

export const t = createTranslator("en");

export type MockApi = ApiClient & Record<keyof ApiClient, Mock>;

/** Every ApiClient method is a vi.fn resolving to `undefined` unless overridden. */
export function makeApi(overrides: Partial<Record<keyof ApiClient, unknown>> = {}): MockApi {
  const base: Record<string, unknown> = {
    getConfig: vi.fn(),
    getLegal: vi.fn(),
    getMe: vi.fn(),
    patchMe: vi.fn(),
    getProviders: vi.fn(),
    verify: vi.fn(),
    getMailboxes: vi.fn(async () => []),
    createMailbox: vi.fn(),
    deleteMailbox: vi.fn(),
    getTransfers: vi.fn(async () => []),
    respondTransfer: vi.fn(),
    getOutbound: vi.fn(async () => []),
    sendOutbound: vi.fn(),
    getDomains: vi.fn(async () => []),
    addDomain: vi.fn(),
    checkDomain: vi.fn(),
    getForwarding: vi.fn(async () => null),
    setForwarding: vi.fn(),
    verifyForwarding: vi.fn(),
    resendForwarding: vi.fn(),
    deleteForwarding: vi.fn(),
    ...overrides,
  };
  for (const [key, value] of Object.entries(base)) {
    if (typeof value === "function" && !vi.isMockFunction(value)) base[key] = vi.fn(value as (...args: unknown[]) => unknown);
  }
  return base as unknown as MockApi;
}
