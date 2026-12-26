import type {
  ApiErrorBody,
  CustomDomain,
  Forwarding,
  LangCode,
  Me,
  Mailbox,
  Name,
  Outbound,
  ProviderId,
  ProviderInfo,
  PublicConfig,
  Transfer,
} from "./types";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export type ApiClientOptions = {
  baseUrl: string;
  /** Returns the raw Telegram initData, or "" outside Telegram. */
  getInitData: () => string;
  fetch?: typeof fetch;
};

export type MailboxCreateBody = { kind: "personal" | "custom"; local_part?: string; message?: string };
export type MailboxCreateResult = { mailbox?: Mailbox; transfer?: Transfer };
export type VerifyBody = { provider: ProviderId; login: string; password: string; hemis_university?: string };
export type MeUpdateBody = { display_name?: Name; locale?: LangCode };

export type OutboundInput = { mailbox_id: string; to: string; subject: string; body: string; files: File[] };
export interface ApiClient {
  getConfig(): Promise<PublicConfig>;
  getLegal(doc: "tos" | "privacy", lang: LangCode): Promise<{ lang: LangCode; markdown: string }>;
  getMe(): Promise<Me>;
  patchMe(body: MeUpdateBody): Promise<Me>;
  getProviders(): Promise<ProviderInfo[]>;
  verify(body: VerifyBody): Promise<Me>;
  getMailboxes(): Promise<Mailbox[]>;
  createMailbox(body: MailboxCreateBody): Promise<MailboxCreateResult>;
  deleteMailbox(id: string): Promise<void>;
  getTransfers(): Promise<Transfer[]>;
  respondTransfer(id: string, accept: boolean): Promise<Transfer>;
  getOutbound(): Promise<Outbound[]>;
  sendOutbound(input: OutboundInput): Promise<Outbound>;
  getDomains(): Promise<CustomDomain[]>;
  addDomain(body: { domain: string; scope: "institution" | "personal" }): Promise<CustomDomain>;
  checkDomain(id: string): Promise<CustomDomain>;
  getForwarding(): Promise<Forwarding | null>;
  setForwarding(email: string): Promise<Forwarding>;
  verifyForwarding(code: string): Promise<Forwarding>;
  resendForwarding(): Promise<Forwarding>;
  deleteForwarding(): Promise<void>;
}

export function createApiClient({ baseUrl, getInitData, fetch: fetchImpl = fetch }: ApiClientOptions): ApiClient {
  async function request<T>(method: string, path: string, opts: { body?: unknown; form?: FormData; auth?: boolean } = {}): Promise<T> {
    const headers: Record<string, string> = {};
    const auth = opts.auth ?? true;
    const initData = auth ? getInitData() : "";
    if (initData) headers.Authorization = `tma ${initData}`;

    let body: BodyInit | undefined;
    if (opts.form) {
      body = opts.form; // browser sets the multipart boundary itself
    } else if (opts.body !== undefined) {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(opts.body);
    }

    const res = await fetchImpl(`${baseUrl}${path}`, { method, headers, body });
    if (res.status === 204) return undefined as T;

    const text = await res.text();
    const parsed = text ? safeJson(text) : undefined;
    if (!res.ok) {
      const err = (parsed as Partial<ApiErrorBody> | undefined)?.error;
      if (err && typeof err.code === "string" && typeof err.message === "string") {
        throw new ApiError(res.status, err.code, err.message);
      }
      throw new ApiError(res.status, "http_error", res.statusText || `HTTP ${res.status}`);
    }
    return parsed as T;
  }

  const enc = encodeURIComponent;

  return {
    getConfig: () => request<PublicConfig>("GET", "/config", { auth: false }),
    getLegal: (doc: "tos" | "privacy", lang: LangCode) =>
      request<{ lang: LangCode; markdown: string }>("GET", `/legal/${enc(doc)}?lang=${enc(lang)}`, { auth: false }),

    getMe: () => request<Me>("GET", "/me"),
    patchMe: (body: MeUpdateBody) => request<Me>("PATCH", "/me", { body }),
    getProviders: () => request<ProviderInfo[]>("GET", "/providers"),
    verify: (body: VerifyBody) => request<Me>("POST", "/verify", { body }),

    getMailboxes: () => request<Mailbox[]>("GET", "/mailboxes"),
    createMailbox: (body: MailboxCreateBody) => request<MailboxCreateResult>("POST", "/mailboxes", { body }),
    deleteMailbox: (id: string) => request<void>("DELETE", `/mailboxes/${enc(id)}`),

    getTransfers: () => request<Transfer[]>("GET", "/transfers"),
    respondTransfer: (id: string, accept: boolean) =>
      request<Transfer>("POST", `/transfers/${enc(id)}/respond`, { body: { accept } }),

    getOutbound: () => request<Outbound[]>("GET", "/outbound"),
    sendOutbound: (input: OutboundInput) => request<Outbound>("POST", "/outbound", { form: outboundForm(input) }),
    getDomains: () => request<CustomDomain[]>("GET", "/domains"),
    addDomain: (body: { domain: string; scope: "institution" | "personal" }) =>
      request<CustomDomain>("POST", "/domains", { body }),
    checkDomain: (id: string) => request<CustomDomain>("POST", `/domains/${enc(id)}/check`),

    getForwarding: () => request<Forwarding | null>("GET", "/forwarding"),
    setForwarding: (email: string) => request<Forwarding>("PUT", "/forwarding", { body: { email } }),
    verifyForwarding: (code: string) => request<Forwarding>("POST", "/forwarding/verify", { body: { code } }),
    resendForwarding: () => request<Forwarding>("POST", "/forwarding/resend"),
    deleteForwarding: () => request<void>("DELETE", "/forwarding"),
  };
}

// Backend streams multipart: text fields must precede every `files` part.
function outboundForm(input: OutboundInput): FormData {
  const form = new FormData();
  form.append("mailbox_id", input.mailbox_id);
  form.append("to", input.to);
  form.append("subject", input.subject);
  form.append("body", input.body);
  for (const file of input.files) form.append("files", file, file.name);
  return form;
}

function safeJson(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return undefined;
  }
}
