// Mirrors the Admin API in docs/contract.md.
export type ProviderId = "emis" | "kundalik" | "hemis";
export type InstitutionStatus = "pending" | "active" | "rejected";
export type MailboxStatus = "pending_domain" | "pending_admin" | "active" | "denied";
export type TransferStatus = "pending" | "completed" | "denied";
export type Decision = "pending" | "accepted" | "declined" | "approved" | "denied";
export type OutboundStatus = "pending" | "approved" | "sent" | "denied" | "failed";
export type DomainStatus = "pending_dns" | "pending_admin" | "active" | "rejected";

export type UserRef = { id: string; telegram_id: number; name: string };

export type Summary = {
  institutions: number;
  mailboxes: number;
  transfers: number;
  outbound: number;
  domains: number;
  users: number;
};

export type Institution = {
  id: string;
  name: string;
  provider: ProviderId;
  /** HEMIS host the users signed in against (e.g. student.tuit.uz); tells a real university from a fake one. */
  source_host: string | null;
  status: InstitutionStatus;
  domain?: string | null;
  created_at: string;
  users: number;
};

export type Mailbox = {
  id: string;
  address?: string | null;
  local_part: string;
  domain?: string | null;
  kind: "personal" | "custom";
  status: MailboxStatus;
  created_at: string;
  owner: UserRef;
  institution_name: string;
};

export type Transfer = {
  id: string;
  address: string;
  from: UserRef;
  to: UserRef;
  message?: string | null;
  owner_decision: Decision;
  admin_decision: Decision;
  status: TransferStatus;
  created_at: string;
};

export type Outbound = {
  id: string;
  mailbox_address: string;
  sender: UserRef;
  to: string;
  subject: string;
  body: string;
  files: { name: string; size: number }[];
  status: OutboundStatus;
  created_at: string;
};

export type CustomDomain = {
  id: string;
  domain: string;
  scope: "institution" | "personal";
  status: DomainStatus;
  owner: UserRef;
  created_at: string;
};

export type User = {
  id: string;
  telegram_id: number;
  name: string;
  verified: boolean;
  provider?: ProviderId | null;
  institution_name?: string | null;
  addresses: string[];
};

export type Recipient = { telegram_id: number; label?: string | null; owner: boolean; added_at?: string | null };

export type Page<T> = { items: T[]; total: number };
