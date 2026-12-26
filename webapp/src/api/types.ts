// Shapes from docs/contract.md (HTTP API + Domain shapes). Keep in sync with the backend.

export type LangCode = "uz" | "ru" | "en" | "kaa" | "tg" | "kk" | "ky";

export type Name = { first: string; last: string };

export type ProviderId = "emis" | "kundalik" | "hemis";

export type Institution = {
  id: string;
  name: string;
  provider: ProviderId;
  status: "pending" | "active" | "rejected";
  domain?: string;
};

export type Me = {
  id: string;
  telegram_id: number;
  locale: LangCode;
  verified: boolean;
  provider?: ProviderId;
  original_name?: Name;
  display_name?: Name;
  institution?: Institution;
};

export type MailboxStatus = "pending_domain" | "pending_admin" | "active" | "denied";

export type Mailbox = {
  id: string;
  address: string;
  local_part: string;
  domain: string;
  kind: "personal" | "custom";
  status: MailboxStatus;
};

export type Transfer = {
  id: string;
  address: string;
  from_user_name: string;
  to_user_name: string;
  message?: string;
  owner_decision: "pending" | "accepted" | "declined";
  admin_decision: "pending" | "approved" | "denied";
  status: "pending" | "completed" | "denied";
  direction: "incoming" | "outgoing";
};

export type OutboundStatus = "pending" | "approved" | "sent" | "denied" | "failed";

export type Outbound = {
  id: string;
  mailbox_address: string;
  to: string;
  subject: string;
  status: OutboundStatus;
  files: { name: string; size: number }[];
  created_at: string;
};

export type DomainStatus = "pending_dns" | "pending_admin" | "active" | "rejected";

export type CustomDomain = {
  id: string;
  domain: string;
  scope: "institution" | "personal";
  status: DomainStatus;
  records: { type: string; name: string; value: string }[];
};

/** Personal address that incoming letters are also sent to (one per user). */
export type Forwarding = { email: string; status: "pending" | "verified"; expires_at?: string };

export type ProviderInfo = { id: ProviderId; title: string };

/** Public subset of botconfig returned by GET /config. */
export type PublicConfig = {
  brand: {
    name: string;
    short_name: string;
    root_domain: string;
    site_url: string;
    app_url: string;
    mx_host: string;
    bot_username: string;
    support_email: string;
    legal_email: string;
    colors: Record<string, string>;
    fonts: { heading: string; body: string };
  };
  languages: LangCode[];
  default_language: LangCode;
  providers: Record<ProviderId, { enabled: boolean; title: string }>;
  limits: {
    inbound_max_bytes: number;
    outbound_max_bytes: number;
    outbound_max_files: number;
    custom_mailboxes_per_user: number;
  };
};

export type ApiErrorBody = { error: { code: string; message: string } };
