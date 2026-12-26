// Invented sample data for VITE_MOCK=1 only.
import type { CustomDomain, Institution, Mailbox, Outbound, Recipient, Transfer, User, UserRef } from "@/api/types";

const at = "2026-12-20T09:30:00Z";
const aziza: UserRef = { id: "u1", telegram_id: 100000001, name: "Aziza Sample" };
const bobur: UserRef = { id: "u2", telegram_id: 100000002, name: "Bobur Sample" };

export function fixtures() {
  const institutions: Institution[] = [
    { id: "i1", name: "Sample school No. 200, Tashkent city, Yunusabad district", provider: "kundalik", source_host: null, status: "pending", created_at: at, users: 3 },
    { id: "i2", name: "Sample academic lyceum", provider: "emis", source_host: null, status: "pending", created_at: at, users: 1 },
    { id: "i3", name: "Sample university", provider: "hemis", source_host: "student.sample.uz", status: "active", domain: "sample.acnet.uz", created_at: at, users: 42 },
    { id: "i4", name: "Sample technical university", provider: "hemis", source_host: "student.sample-tuit.example.org", status: "pending", created_at: at, users: 1 },
  ];
  const mailboxes: Mailbox[] = [
    { id: "m1", address: "counselor@sample.acnet.uz", local_part: "counselor", domain: "sample.acnet.uz", kind: "custom", status: "pending_admin", created_at: at, owner: aziza, institution_name: "Sample university" },
    { id: "m2", address: "bobur.sample@sample.acnet.uz", local_part: "bobur.sample", domain: "sample.acnet.uz", kind: "personal", status: "active", created_at: at, owner: bobur, institution_name: "Sample university" },
    { id: "m3", local_part: "aziza.sample", kind: "personal", status: "pending_domain", created_at: at, owner: aziza, institution_name: "Sample school No. 200" },
  ];
  const transfers: Transfer[] = [
    { id: "t1", address: "bobur.sample@sample.acnet.uz", from: bobur, to: aziza, message: "This address was mine last year.", owner_decision: "pending", admin_decision: "pending", status: "pending", created_at: at },
  ];
  const outbound: Outbound[] = [
    { id: "o1", mailbox_address: "bobur.sample@sample.acnet.uz", sender: bobur, to: "admissions@example.org", subject: "Application documents", body: "Dear admissions office,\n\nI am sending my transcript and the recommendation letter for the spring programme.\nPlease confirm that you received them.\n\nRegards,\nBobur", files: [{ name: "transcript.pdf", size: 482_000 }, { name: "recommendation.pdf", size: 1_900_000 }], status: "pending", created_at: at },
  ];
  const domains: CustomDomain[] = [
    { id: "d1", domain: "mail.example.org", scope: "institution", status: "pending_admin", owner: aziza, created_at: at },
  ];
  const users: User[] = [
    { id: "u1", telegram_id: 100000001, name: "Aziza Sample", verified: true, provider: "hemis", institution_name: "Sample university", addresses: ["counselor@sample.acnet.uz"] },
    { id: "u2", telegram_id: 100000002, name: "Bobur Sample", verified: true, provider: "hemis", institution_name: "Sample university", addresses: ["bobur.sample@sample.acnet.uz"] },
    { id: "u3", telegram_id: 100000003, name: "", verified: false, addresses: [] },
  ];
  const recipients: Recipient[] = [
    { telegram_id: 100000009, label: null, owner: true },
    { telegram_id: 100000001, label: "Moderator", owner: false, added_at: at },
  ];
  return { institutions, mailboxes, transfers, outbound, domains, users, recipients };
}
