import botconfig from "../../../config/botconfig.json";
import type {
  CustomDomain,
  Forwarding,
  LangCode,
  Mailbox,
  Me,
  Name,
  Outbound,
  ProviderId,
  PublicConfig,
  Transfer,
} from "../api/types";

export type MockScenario = "active" | "pending" | "rejected" | "unverified";

export type MockState = {
  me: Me;
  mailboxes: Mailbox[];
  transfers: Transfer[];
  outbound: Outbound[];
  domains: CustomDomain[];
  forwarding: Forwarding | null;
};

/** Public config built from config/botconfig.json, the same subset the API serves. */
export function publicConfigFromBotconfig(): PublicConfig {
  const b = botconfig;
  return {
    brand: {
      name: b.brand.name,
      short_name: b.brand.short_name,
      root_domain: b.brand.root_domain,
      site_url: b.brand.site_url,
      app_url: b.brand.app_url,
      mx_host: b.brand.mx_host,
      bot_username: b.brand.bot_username,
      support_email: b.brand.support_email,
      legal_email: b.brand.legal_email,
      colors: { ...b.brand.colors },
      fonts: { ...b.brand.fonts },
    },
    languages: [...b.languages] as LangCode[],
    default_language: b.default_language as LangCode,
    providers: b.providers as PublicConfig["providers"],
    limits: { ...b.limits },
  };
}

export const MOCK_NAME: Name = { first: "Aziz", last: "Karimov" };
export const MOCK_SLUG = "200maktab";
const HOUR = 3_600_000;

export function dnsRecords(domain: string, mxHost: string): CustomDomain["records"] {
  return [
    { type: "MX", name: domain, value: `10 ${mxHost}` },
    { type: "TXT", name: `_acnet.${domain}`, value: `acnet-verify=mock-${domain.replace(/\./g, "-")}` },
  ];
}

/** Sample state for one scenario. Timestamps are relative to `now`. */
export function initialState(config: PublicConfig, scenario: MockScenario, now = Date.now()): MockState {
  const root = config.brand.root_domain;
  const base = { id: "user-1", telegram_id: 424242001, locale: config.default_language };
  if (scenario === "unverified") {
    return {
      me: { ...base, verified: false },
      mailboxes: [],
      transfers: [],
      outbound: [],
      domains: [],
      forwarding: null,
    };
  }

  const domain = `${MOCK_SLUG}.${root}`;
  const instStatus = scenario === "pending" ? "pending" : scenario === "rejected" ? "rejected" : "active";
  const active = instStatus === "active";
  const provider: ProviderId = "kundalik";
  const me: Me = {
    ...base,
    verified: true,
    provider,
    original_name: MOCK_NAME,
    display_name: MOCK_NAME,
    institution: {
      id: "inst-200",
      name: "200-maktab",
      provider,
      status: instStatus,
      ...(active ? { domain } : {}),
    },
  };

  const mailboxes: Mailbox[] = [
    {
      id: "mbx-1",
      address: `aziz.karimov@${domain}`,
      local_part: "aziz.karimov",
      domain,
      kind: "personal",
      status: active ? "active" : "pending_domain",
    },
    { id: "mbx-2", address: `counselor@${domain}`, local_part: "counselor", domain, kind: "custom", status: "pending_admin" },
  ];

  const outbound: Outbound[] = [
    {
      id: "out-1",
      mailbox_address: mailboxes[0].address,
      to: "admissions@example.org",
      subject: "Application documents",
      status: "sent",
      files: [{ name: "passport.pdf", size: 420_000 }],
      created_at: new Date(now - 26 * HOUR).toISOString(),
    },
    {
      id: "out-2",
      mailbox_address: mailboxes[0].address,
      to: "registrar@example.org",
      subject: "Transcript request",
      status: "pending",
      files: [],
      created_at: new Date(now - HOUR).toISOString(),
    },
    {
      id: "out-3",
      mailbox_address: mailboxes[1].address,
      to: "press@example.com",
      subject: "School news",
      status: "denied",
      files: [{ name: "news.docx", size: 88_000 }],
      created_at: new Date(now - 5 * HOUR).toISOString(),
    },
  ];

  const transfers: Transfer[] = [
    {
      id: "tr-in-1",
      address: `director@${domain}`,
      from_user_name: "Dilnoza Rahimova",
      to_user_name: "Aziz Karimov",
      message: "I am the new school director.",
      owner_decision: "pending",
      admin_decision: "pending",
      status: "pending",
      direction: "incoming",
    },
    {
      id: "tr-out-1",
      address: `office@${domain}`,
      from_user_name: "Aziz Karimov",
      to_user_name: "Sardor Ergashev",
      owner_decision: "accepted",
      admin_decision: "pending",
      status: "pending",
      direction: "outgoing",
    },
  ];

  const domains: CustomDomain[] = [
    {
      id: "dom-1",
      domain: "200maktab.example.uz",
      scope: "institution",
      status: "pending_dns",
      records: dnsRecords("200maktab.example.uz", config.brand.mx_host),
    },
  ];

  return { me, mailboxes, transfers, outbound, domains, forwarding: null };
}
