import type {
  CustomDomain,
  DomainStatus,
  Institution,
  InstitutionStatus,
  Mailbox,
  MailboxStatus,
  Outbound,
  OutboundStatus,
  Page,
  Recipient,
  Summary,
  Transfer,
  TransferStatus,
  User,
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

export type PageQuery = { q?: string; limit?: number; offset?: number };

export type ApiClientOptions = {
  baseUrl?: string;
  fetch?: typeof fetch;
  /** Called when a signed-in request is rejected with 401 (cookie expired or ownership revoked). */
  onUnauthorized?: () => void;
};

export type AdminApi = ReturnType<typeof createApiClient>;

export function createApiClient({ baseUrl = "/api/v1/admin", fetch: fetchImpl, onUnauthorized }: ApiClientOptions = {}) {
  async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
    const headers: Record<string, string> = {};
    // CSRF guard required by the backend on every state-changing request.
    if (method !== "GET") headers["X-Acnet-Admin"] = "1";
    if (body !== undefined) headers["Content-Type"] = "application/json";

    let res: Response;
    try {
      res = await (fetchImpl ?? fetch)(`${baseUrl}${path}`, {
        method,
        headers,
        credentials: "same-origin",
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    } catch {
      throw new ApiError(0, "network", "network error");
    }
    if (res.status === 204) return undefined as T;

    let parsed: unknown;
    try {
      parsed = await res.json();
    } catch {
      parsed = undefined;
    }
    if (!res.ok) {
      if (res.status === 401 && path !== "/session") onUnauthorized?.();
      const err = (parsed as { error?: { code?: unknown; message?: unknown } } | undefined)?.error;
      if (typeof err?.code === "string") throw new ApiError(res.status, err.code, String(err.message ?? ""));
      throw new ApiError(res.status, "http_error", `HTTP ${res.status}`);
    }
    if (parsed === undefined) throw new ApiError(res.status, "http_error", "invalid response");
    return parsed as T;
  }

  const enc = encodeURIComponent;
  const query = (params: Record<string, string | number | undefined>) => {
    const search = new URLSearchParams();
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== "") search.set(key, String(value));
    }
    return search.size ? `?${search}` : "";
  };
  const decide = <T>(resource: string, id: string, approve: boolean) =>
    request<T>("POST", `/${resource}/${enc(id)}/decide`, { approve });

  return {
    createSession: (token: string) => request<{ telegram_id: number }>("POST", "/session", { token }),
    getSession: () => request<{ telegram_id: number }>("GET", "/session"),
    deleteSession: () => request<void>("DELETE", "/session"),
    getSummary: () => request<Summary>("GET", "/summary"),

    getInstitutions: (status?: InstitutionStatus) => request<Institution[]>("GET", `/institutions${query({ status })}`),
    setInstitutionDomain: (id: string, slug: string) =>
      request<Institution>("POST", `/institutions/${enc(id)}/domain`, { slug }),
    rejectInstitution: (id: string) => request<Institution>("POST", `/institutions/${enc(id)}/reject`),

    getMailboxes: (params: PageQuery & { status?: MailboxStatus }) =>
      request<Page<Mailbox>>("GET", `/mailboxes${query(params)}`),
    decideMailbox: (id: string, approve: boolean) => decide<Mailbox>("mailboxes", id, approve),
    reassignMailbox: (id: string, telegramId: number) =>
      request<Mailbox>("POST", `/mailboxes/${enc(id)}/reassign`, { telegram_id: telegramId }),

    getTransfers: (status?: TransferStatus) => request<Transfer[]>("GET", `/transfers${query({ status })}`),
    decideTransfer: (id: string, approve: boolean) => decide<Transfer>("transfers", id, approve),

    getOutbound: (status?: OutboundStatus) => request<Outbound[]>("GET", `/outbound${query({ status })}`),
    decideOutbound: (id: string, approve: boolean) => decide<Outbound>("outbound", id, approve),

    getDomains: (status?: DomainStatus) => request<CustomDomain[]>("GET", `/domains${query({ status })}`),
    decideDomain: (id: string, approve: boolean) => decide<CustomDomain>("domains", id, approve),

    getUsers: (params: PageQuery) => request<Page<User>>("GET", `/users${query(params)}`),

    getRecipients: () => request<Recipient[]>("GET", "/recipients"),
    addRecipient: (telegramId: number, label?: string) =>
      request<Recipient>("POST", "/recipients", { telegram_id: telegramId, ...(label ? { label } : {}) }),
    removeRecipient: (telegramId: number) => request<void>("DELETE", `/recipients/${telegramId}`),
  };
}
