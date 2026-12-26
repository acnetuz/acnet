import { ApiError, type AdminApi } from "@/api/client";
import { fixtures } from "./fixtures";

/**
 * In-memory Admin API for visual review (`VITE_MOCK=1`). `?state=anon` shows the signed-out screen,
 * `?state=error` a server failure.
 */
export function createMockApi(search: string): AdminApi {
  const db = fixtures();
  const state = new URLSearchParams(search).get("state");

  const byStatus = <R extends { status: string }>(rows: R[], status?: string) =>
    status ? rows.filter((r) => r.status === status) : rows;
  const find = <R extends { id: string }>(rows: R[], id: string): R => {
    const row = rows.find((r) => r.id === id);
    if (!row) throw new ApiError(404, "not_found", "");
    return row;
  };
  const page = <R>(rows: R[], q = "", offset = 0, limit = 50) => {
    const hits = rows.filter((r) => JSON.stringify(r).toLowerCase().includes(q.toLowerCase()));
    return { items: hits.slice(offset, offset + limit), total: hits.length };
  };
  const session = async () => {
    if (state === "anon") throw new ApiError(401, "unauthorized", "");
    if (state === "error") throw new ApiError(502, "http_error", "");
    return { telegram_id: db.recipients[0].telegram_id };
  };

  return {
    createSession: session,
    getSession: session,
    deleteSession: async () => {},
    getSummary: async () => ({
      institutions: byStatus(db.institutions, "pending").length,
      mailboxes: byStatus(db.mailboxes, "pending_admin").length,
      transfers: byStatus(db.transfers, "pending").length,
      outbound: byStatus(db.outbound, "pending").length,
      domains: byStatus(db.domains, "pending_admin").length,
      users: db.users.length,
    }),
    getInstitutions: async (status) => byStatus(db.institutions, status),
    setInstitutionDomain: async (id, slug) => {
      if (db.institutions.some((i) => i.domain === `${slug}.${__ROOT_DOMAIN__}`)) throw new ApiError(409, "slug_taken", "");
      return Object.assign(find(db.institutions, id), { status: "active", domain: `${slug}.${__ROOT_DOMAIN__}` });
    },
    rejectInstitution: async (id) => Object.assign(find(db.institutions, id), { status: "rejected" }),
    getMailboxes: async ({ status, q, offset, limit }) => page(byStatus(db.mailboxes, status), q, offset, limit),
    decideMailbox: async (id, approve) => Object.assign(find(db.mailboxes, id), { status: approve ? "active" : "denied" }),
    reassignMailbox: async (id, telegramId) => {
      const user = db.users.find((u) => u.telegram_id === telegramId);
      if (!user) throw new ApiError(404, "user_not_found", "");
      return Object.assign(find(db.mailboxes, id), { owner: { id: user.id, telegram_id: telegramId, name: user.name } });
    },
    getTransfers: async (status) => byStatus(db.transfers, status),
    decideTransfer: async (id, approve) =>
      Object.assign(find(db.transfers, id), {
        admin_decision: approve ? "approved" : "denied",
        status: approve ? "pending" : "denied",
      }),
    getOutbound: async (status) => byStatus(db.outbound, status),
    decideOutbound: async (id, approve) => Object.assign(find(db.outbound, id), { status: approve ? "approved" : "denied" }),
    getDomains: async (status) => byStatus(db.domains, status),
    decideDomain: async (id, approve) => Object.assign(find(db.domains, id), { status: approve ? "active" : "rejected" }),
    getUsers: async ({ q, offset, limit }) => page(db.users, q, offset, limit),
    getRecipients: async () => [...db.recipients],
    addRecipient: async (telegramId, label) => {
      const recipient = { telegram_id: telegramId, label, owner: false };
      db.recipients.push(recipient);
      return recipient;
    },
    removeRecipient: async (telegramId) => {
      db.recipients = db.recipients.filter((r) => r.telegram_id !== telegramId);
    },
  };
}
