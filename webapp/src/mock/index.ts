import { ApiError, type ApiClient, type MailboxCreateBody, type MailboxCreateResult, type VerifyBody } from "../api/client";
import type { CustomDomain, Forwarding, LangCode, Me, Mailbox, Outbound, ProviderId, PublicConfig, Transfer } from "../api/types";
import { validateCustomDomain, validateLocalPart } from "../lib/domain";
import { dnsRecords, initialState, MOCK_NAME, MOCK_SLUG, publicConfigFromBotconfig, type MockScenario, type MockState } from "./fixtures";

export type { MockScenario } from "./fixtures";
export { publicConfigFromBotconfig } from "./fixtures";

const SCENARIOS: readonly MockScenario[] = ["active", "pending", "rejected", "unverified"];
/** Local parts that another owner already holds, so requesting them creates a transfer. */
const FOREIGN_LOCAL_PARTS: Record<string, true> = { director: true, office: true, principal: true };
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
/** The code the mock "emails" for forwarding verification. */
export const MOCK_CODE = "123456";
const localKey = (address: string) => address.replaceAll(".", "");

/** Reads `?mock=<scenario>` from the page URL; unknown values fall back to "active". */
export function scenarioFromSearch(search: string): MockScenario {
  const value = new URLSearchParams(search).get("mock");
  return SCENARIOS.find((s) => s === value) ?? "active";
}

export type MockOptions = {
  config?: PublicConfig;
  scenario?: MockScenario;
  /** Simulated network delay in ms. Tests pass 0. */
  latencyMs?: number;
};

function legalSample(name: string, doc: "tos" | "privacy"): string {
  if (doc === "tos") {
    return `# Terms of service\n\n${name} gives students and staff a free address on their institution's domain.\n\n## Use\n\n- Use the address for education only.\n- Letters are checked by an administrator before they leave the service.\n\n## Limits\n\nThe service does not store letters. Incoming mail is relayed to your Telegram chat.`;
  }
  return `# Privacy policy\n\n${name} uses your login only to verify your institution account. Credentials are never stored or logged.\n\n## Data\n\n- Name and institution are kept to show your address.\n- Letters are not kept after they are relayed.`;
}

/**
 * In-memory API for VITE_MOCK=1 and the browser preview. Implements ApiClient
 * with sample data for each scenario. Every result is copied so callers cannot
 * change the store.
 */
export function createMockApi({ config = publicConfigFromBotconfig(), scenario = "active", latencyMs = 250 }: MockOptions = {}): ApiClient {
  const state: MockState = initialState(config, scenario);
  const root = config.brand.root_domain;
  let seq = 100;
  const nextId = (prefix: string) => `${prefix}-${++seq}`;
  const checks = new Map<string, number>();
  let codeSends = 0;
  let codeAttempts = 0;

  const sendCode = (email: string): Forwarding => {
    if (++codeSends > 5) throw new ApiError(429, "rate_limited", "Too many codes");
    codeAttempts = 0;
    state.forwarding = { email, status: "pending", expires_at: new Date(Date.now() + 30 * 60_000).toISOString() };
    return state.forwarding;
  };
  const pendingForwarding = (): Forwarding => {
    if (state.forwarding?.status !== "pending") throw notFound();
    return state.forwarding;
  };

  const pause = () => (latencyMs > 0 ? new Promise<void>((resolve) => setTimeout(resolve, latencyMs)) : Promise.resolve());
  async function call<T>(fn: () => T): Promise<T> {
    await pause();
    return structuredClone(fn());
  }

  const requireVerified = (): Me => {
    if (!state.me.verified) throw new ApiError(403, "forbidden", "Verify an institution first");
    return state.me;
  };
  const notFound = () => new ApiError(404, "not_found", "Not found");
  const invalid = (message: string) => new ApiError(422, "validation", message);
  const conflict = () => new ApiError(409, "conflict", "Already exists");
  const ownerName = () => `${MOCK_NAME.first} ${MOCK_NAME.last}`;

  return {
    getConfig: () => call(() => config),
    getLegal: (doc, lang: LangCode) => call(() => ({ lang, markdown: legalSample(config.brand.name, doc) })),

    getMe: () => call(() => state.me),
    patchMe: (body) =>
      call(() => {
        if (body.display_name) requireVerified();
        if (body.display_name) state.me = { ...state.me, display_name: body.display_name };
        if (body.locale) state.me = { ...state.me, locale: body.locale };
        return state.me;
      }),
    getProviders: () =>
      call(() =>
        (Object.entries(config.providers) as [ProviderId, { enabled: boolean; title: string }][])
          .filter(([, p]) => p.enabled)
          .map(([id, p]) => ({ id, title: p.title })),
      ),
    verify: (body: VerifyBody) =>
      call(() => {
        if (body.login === "limit") throw new ApiError(429, "rate_limited", "Too many attempts");
        if (body.login === "wrong" || body.password === "wrong") {
          throw new ApiError(422, "invalid_credentials", "Login or password is incorrect");
        }
        const university = body.hemis_university?.trim();
        if (body.provider === "hemis" && !university) throw invalid("hemis_university is required");
        state.me = {
          ...state.me,
          verified: true,
          provider: body.provider,
          original_name: MOCK_NAME,
          display_name: MOCK_NAME,
          institution: {
            id: "inst-new",
            name: body.provider === "hemis" && university ? university : "200-maktab",
            provider: body.provider,
            status: "pending",
          },
        };
        return state.me;
      }),

    getMailboxes: () => call(() => state.mailboxes),
    createMailbox: (body: MailboxCreateBody) =>
      call((): MailboxCreateResult => {
        const me = requireVerified();
        const inst = me.institution;
        const domain = inst?.domain ?? `${MOCK_SLUG}.${root}`;
        const active = inst?.status === "active";

        if (body.kind === "personal") {
          const localPart = `${MOCK_NAME.first}.${MOCK_NAME.last}`.toLowerCase();
          const address = `${localPart}@${domain}`;
          if (state.mailboxes.some((m) => localKey(m.address) === localKey(address))) throw conflict();
          const mailbox: Mailbox = {
            id: nextId("mbx"),
            address,
            local_part: localPart,
            domain,
            kind: "personal",
            status: active ? "active" : "pending_domain",
          };
          state.mailboxes.push(mailbox);
          return { mailbox };
        }

        const check = validateLocalPart(body.local_part ?? "");
        if (!check.ok) throw invalid("Invalid local part");
        const customCount = state.mailboxes.filter((m) => m.kind === "custom").length;
        if (customCount >= config.limits.custom_mailboxes_per_user) throw invalid("Custom mailbox limit reached");
        const address = `${check.localPart}@${domain}`;
        if (state.mailboxes.some((m) => localKey(m.address) === localKey(address))) throw conflict();

        if (FOREIGN_LOCAL_PARTS[localKey(check.localPart)] === true) {
          const transfer: Transfer = {
            id: nextId("tr"),
            address,
            from_user_name: ownerName(),
            to_user_name: "Sardor Ergashev",
            message: body.message?.trim() || undefined,
            owner_decision: "pending",
            admin_decision: "pending",
            status: "pending",
            direction: "outgoing",
          };
          state.transfers.unshift(transfer);
          return { transfer };
        }

        const mailbox: Mailbox = {
          id: nextId("mbx"),
          address,
          local_part: check.localPart,
          domain,
          kind: "custom",
          status: "pending_admin",
        };
        state.mailboxes.push(mailbox);
        return { mailbox };
      }),
    deleteMailbox: (id) =>
      call(() => {
        requireVerified();
        const index = state.mailboxes.findIndex((m) => m.id === id);
        if (index < 0) throw notFound();
        state.mailboxes.splice(index, 1);
      }),

    getTransfers: () => call(() => state.transfers),
    respondTransfer: (id, accept) =>
      call(() => {
        requireVerified();
        const transfer = state.transfers.find((t) => t.id === id);
        if (!transfer) throw notFound();
        if (transfer.direction !== "incoming") throw new ApiError(403, "forbidden", "Only the owner can respond");
        if (transfer.owner_decision !== "pending") throw conflict();
        transfer.owner_decision = accept ? "accepted" : "declined";
        if (!accept) transfer.status = "denied";
        return transfer;
      }),

    getOutbound: () => call(() => state.outbound),
    sendOutbound: (input) =>
      call((): Outbound => {
        requireVerified();
        const mailbox = state.mailboxes.find((m) => m.id === input.mailbox_id);
        if (!mailbox) throw notFound();
        if (mailbox.status !== "active") throw new ApiError(403, "forbidden", "Mailbox is not active");
        const to = input.to.trim();
        if (!EMAIL.test(to)) throw invalid("Invalid recipient");
        const files = input.files;
        if (files.length > config.limits.outbound_max_files) throw invalid("Too many files");
        const total = files.reduce((sum, f) => sum + f.size, 0);
        if (total > config.limits.outbound_max_bytes) throw invalid("Files are too large");
        const item: Outbound = {
          id: nextId("out"),
          mailbox_address: mailbox.address,
          to,
          subject: input.subject.trim(),
          status: "pending",
          files: files.map((f) => ({ name: f.name, size: f.size })),
          created_at: new Date().toISOString(),
        };
        state.outbound.unshift(item);
        return item;
      }),

    getDomains: () => call(() => state.domains),
    addDomain: (body) =>
      call((): CustomDomain => {
        requireVerified();
        const check = validateCustomDomain(body.domain, root);
        if (!check.ok) throw invalid(check.reason);
        if (state.domains.some((d) => d.domain === check.domain)) throw conflict();
        const domain: CustomDomain = {
          id: nextId("dom"),
          domain: check.domain,
          scope: body.scope,
          status: "pending_dns",
          records: dnsRecords(check.domain, config.brand.mx_host),
        };
        state.domains.push(domain);
        return domain;
      }),
    checkDomain: (id) =>
      call((): CustomDomain => {
        requireVerified();
        const domain = state.domains.find((d) => d.id === id);
        if (!domain) throw notFound();
        // The mock treats DNS as visible from the second check on.
        const count = (checks.get(id) ?? 0) + 1;
        checks.set(id, count);
        if (count >= 2 && domain.status === "pending_dns") domain.status = "pending_admin";
        return domain;
      }),

    getForwarding: () => call(() => state.forwarding),
    setForwarding: (email) =>
      call(() => {
        requireVerified();
        const value = email.trim().toLowerCase();
        if (!EMAIL.test(value)) throw new ApiError(422, "invalid_email", "Invalid email");
        const host = value.slice(value.indexOf("@") + 1);
        if (host === root || host.endsWith(`.${root}`)) throw new ApiError(422, "own_domain", "Use an outside address");
        if (!state.mailboxes.some((m) => m.status === "active")) throw new ApiError(409, "mailbox_required", "No active mailbox");
        return sendCode(value);
      }),
    verifyForwarding: (code) =>
      call(() => {
        const current = pendingForwarding();
        if (codeAttempts >= 5) throw new ApiError(422, "code_expired", "Code expired");
        if (code !== MOCK_CODE) {
          codeAttempts++;
          throw new ApiError(422, "invalid_code", "Wrong code");
        }
        state.forwarding = { email: current.email, status: "verified" };
        return state.forwarding;
      }),
    resendForwarding: () => call(() => sendCode(pendingForwarding().email)),
    deleteForwarding: () =>
      call(() => {
        state.forwarding = null;
      }),
  };
}

