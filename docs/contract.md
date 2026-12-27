# acnet.uz — architecture contract (frozen for parallel work)

delivery_mode: standard. Monorepo, MIT, public.

## Product
Free institutional email for Uzbek schools, lyceums, technical schools, colleges and universities.
Mail has **no storage**: inbound mail to `<local>@<slug>.acnet.uz` (or a verified custom domain)
is relayed to the owner's Telegram chat by the bot; outbound letters go through admin moderation.

## Layout
| Path | Owner stack |
|---|---|
| `backend/` | Python 3.12, uv, package `acnet`: FastAPI (mini-app API + Telegram webhook), aiogram 3, SQLite (`sqlite3`; pymongo kept for `STORAGE=mongo`), aiosmtpd (inbound SMTP :25), aiosmtplib + dkimpy (direct MX outbound with DKIM), dnspython |
| `backend/acnet/domain` | entities, value objects, domain errors — pure, no I/O |
| `backend/acnet/application` | use cases (services) + `ports.py` (Protocols). Depends on domain only |
| `backend/acnet/infrastructure` | `sqlite/` (default storage: `memory/` written through to a file), `memory/`, `mongo/` (kept, not deployed), `providers/` (EMIS, Kundalik/eMaktab, HEMIS), `mail/`, `dns/`, `telegram/` |
| `backend/acnet/interfaces` | `http/` (FastAPI routers), `bot/` (aiogram handlers, admin callbacks), `smtp/` (aiosmtpd handler) |
| `backend/acnet/locales/<lang>.json` | bot strings |
| `webapp/` | Telegram Mini App, Vite + React + TS + Tailwind; started from `~/Projects/components/templates/telegram-app`, components from `~/Projects/components/` |
| `site/` | Astro + React islands + Tailwind, `acnet.uz`; starts from `~/Projects/components/templates/admissions-landing` look |
| `brand/` | HTML sources for icon, banner, og image, bot photo, rendered with headless Chromium; renders copied to `site/public/brand`, `webapp/public/brand`, `backend/assets`, `misc/images` |
| `config/botconfig.json` | **all** brand strings, bot username, domains, colors, icon paths, enabled providers, limits. Nothing brand-specific is hardcoded. |
| `legal/{tos,privacy}.<lang>.md` | ToS / Privacy, editable files, served by API and site |
| `deploy/` | `compose.yaml` (acnet, caddy), optional `compose.status.yaml` (uptime-kuma), `Caddyfile` |

## Languages
Codes everywhere: `uz` (Latin), `ru`, `en`, `kaa` (Karakalpak), `tg` (Tajik), `kk` (Kazakh), `ky` (Kyrgyz). Default `uz`.

## Visual identity
Academic: font **Libertinus Serif** (headings) + **Inter** (UI body). Colors (also in botconfig):
navy `#14213D`, oxford ink `#1F2A44`, parchment `#F7F3EA`, gold `#B08D57`, burgundy `#7A1F2B`, muted `#6B7280`.

## Env (backend)
`BOT_TOKEN`, `WEBHOOK_SECRET`, `ADMIN_IDS` (comma list of Telegram user ids), `STORAGE=sqlite`, `SQLITE_PATH`, `STATIC_DIR`,
`PUBLIC_API_URL` (https://app.acnet.uz), `CONFIG_PATH=config/botconfig.json`, `LEGAL_DIR=legal`,
`DKIM_SELECTOR=acnet`, `DKIM_PRIVATE_KEY_PATH`, `SMTP_LISTEN_PORT=25`, `SMTP_HOSTNAME=mx.acnet.uz`,
`EMIS_GATEWAY_URL`, `KUNDALIK_BASE_URL`, `HEMIS_BASE_URL_TEMPLATE`.

## Collections (SQLite tables; Mongo collections when `STORAGE=mongo`)
`users`, `institutions`, `mailboxes`, `transfers`, `outbound`, `custom_domains`.

## Domain rules
1. **Verification**: user submits provider + login + password in mini app. Backend calls provider `login` then `getme`;
   credentials live only in memory for that call, never stored or logged. Stored: provider, external id, first/last name
   (original), institution external id + name. `display_name` defaults to original; user may edit it.
2. **Institution**: keyed by `(provider, external_institution_id)`. First verified user of unknown institution → status
   `pending`, admin notified in Telegram with inline button "Set domain". Admin replies with slug (`^[a-z0-9-]{2,40}$`,
   unique, not reserved: `www app api mx mail admin`) → status `active`, domain `<slug>.acnet.uz`. Admin may reject → users notified.
3. **Personal mailbox**: local part = transliterated `first.last` (lowercase ascii, `[a-z0-9.-]`). If display name equals
   original name → auto-approved (active immediately if institution active, else `pending_domain` and activated on
   domain confirmation). If display name changed → `pending_admin`, admin approves/denies.
4. **Custom mailbox** (e.g. `counselor@200maktab.acnet.uz`): requested with free local part → `pending_admin`.
5. **Transfer**: requesting a local part already owned → creates `transfer` with optional message; notification with the
   message to previous owner **and** admin. Previous owner accepts/declines; admin approves/denies. Moves on owner-accept + admin-approve.
   Any denial → requester notified.
6. **Outbound**: user writes to/subject/body + files in mini app → API relays files straight to the admin chat
   (`sendDocument`, multipart streamed from the request, never written to disk, never parsed) and stores only Telegram
   `file_id`s. Admin approves/denies. On approve, sender fetches files via Bot API `getFile` link and sends via direct MX
   with DKIM. On deny → user notified.
7. **Inbound**: SMTP accepts RCPT only for active mailboxes on active domains; relays text body + attachments to owner's chat. Size cap from config.
8. **Custom domain** (institution or personal scope): user adds domain → backend returns records
   `MX 10 mx.acnet.uz` and `TXT acnet-verify=<token>` on `_acnet.<domain>`; user presses Check → backend validates via DNS →
   status `pending_admin` → admin approves per organization → `active`.
9. Every denial anywhere → requester gets a Telegram notification.

## HTTP API (prefix `/api/v1`, auth header `Authorization: tma <Telegram initData>`, validated with HMAC of BOT_TOKEN, max age 24h)
Errors: `{"error": {"code": str, "message": str}}` with 400/401/403/404/409/422.

| Method | Path | Body | Response |
|---|---|---|---|
| GET | `/config` (no auth) | – | public botconfig subset |
| GET | `/legal/{doc}?lang=` (no auth) | doc ∈ tos, privacy | `{lang, markdown}` |
| GET | `/me` | – | `Me` |
| PATCH | `/me` | `{display_name?: {first,last}, locale?}` | `Me` |
| GET | `/providers` | – | `[{id: "emis"\|"kundalik"\|"hemis", title}]` |
| POST | `/verify` | `{provider, login, password, hemis_university?: str}` | `Me` |
| GET | `/mailboxes` | – | `[Mailbox]` |
| POST | `/mailboxes` | `{kind: "personal"\|"custom", local_part?, message?}` | `{mailbox?: Mailbox, transfer?: Transfer}` |
| DELETE | `/mailboxes/{id}` | – | 204 |
| GET | `/transfers` | – | `[Transfer]` (incoming + outgoing) |
| POST | `/transfers/{id}/respond` | `{accept: bool}` | `Transfer` |
| GET | `/outbound` | – | `[Outbound]` |
| POST | `/outbound` | multipart: `mailbox_id, to, subject, body, files[]` | `Outbound` |
| GET | `/domains` | – | `[CustomDomain]` |
| POST | `/domains` | `{domain, scope: "institution"\|"personal"}` | `CustomDomain` |
| POST | `/domains/{id}/check` | – | `CustomDomain` |
| POST | `/telegram/webhook` | Telegram update, header `X-Telegram-Bot-Api-Secret-Token` | 200 |

Shapes:
- `Me {id, telegram_id, locale, verified: bool, provider?, original_name?: {first,last}, display_name?: {first,last}, institution?: Institution}`
- `Institution {id, name, provider, status: "pending"|"active"|"rejected", domain?}`
- `Mailbox {id, address, local_part, domain, kind, status: "pending_domain"|"pending_admin"|"active"|"denied"}`
- `Transfer {id, address, from_user_name, to_user_name, message?, owner_decision: "pending"|"accepted"|"declined", admin_decision: same+"approved"|"denied", status: "pending"|"completed"|"denied", direction: "incoming"|"outgoing"}`
- `Outbound {id, mailbox_address, to, subject, status: "pending"|"approved"|"sent"|"denied"|"failed", files: [{name, size}], created_at}`
- `CustomDomain {id, domain, scope, status: "pending_dns"|"pending_admin"|"active"|"rejected", records: [{type, name, value}]}`

## Bot startup (on app start)
`setWebhook(PUBLIC_API_URL + /api/v1/telegram/webhook, secret_token)`, `setChatMenuButton(web_app=app url)`,
`setMyDescription` / `setMyShortDescription` / `setMyName` per language from botconfig, `setMyCommands`.
Profile photo cannot be set by Bot API — `docs/selfhost.md` explains uploading `backend/assets/bot-photo.png` via BotFather.

## Identity providers port (`acnet.application.ports.IdentityProvider`)
`async def verify(login, password, *, extra: dict) -> VerifiedIdentity` raising `InvalidCredentials` / `ProviderUnavailable`.
Each provider = repository-like adapter + service, replaceable via `config.providers` and env base URLs; tests use `respx`.

## Addendum: admin web, forwarding, aliases, status page (frozen 2026-12-26)

### Palette and logo
`config/botconfig.json` `brand.colors` keys: `primary #004C84`, `primary_dark #00365E`, `accent #C4E6FF`, `bg #FFFFFF`,
`surface #F3F8FC`, `ink #0F1E2E`, `muted #56677A`, `danger #B42318`. The old navy/parchment/gold/burgundy keys are removed;
CSS vars are `--c-<key>` (`--c-primary_dark`). No cream/parchment anywhere. The logo everywhere is `site/public/brand/icon.svg`
(copied into each app's public dir). New brand key `admin_url: https://admin.acnet.uz`.
`reserved_slugs` includes `admin`, `status`.

### Address aliases
`<a.b+tag>@domain` resolves like Gmail: everything from the first `+` is ignored and dots are ignored, case-insensitive.
Mailboxes are unique per institution by **local key** = local part without dots (derived from the local part; with Mongo a `local_key` field, backfilled for
existing documents at startup). `find_open(institution_id, local)` and `find_by_address(local, domain)` match by local key,
so requesting a dot variant of a taken address is a transfer request / `already_yours`. `+` is never allowed when creating.
Role names (`admin administrator postmaster hostmaster webmaster abuse security root noreply no-reply support`, compared by
local key) cannot be requested, personal mailboxes included: 422 `reserved_local_part`.

### Request limits
Display first/last name: 64 characters each (`invalid_name`). One open transfer per requester and mailbox (409
`transfer_pending`). Per Telegram user: `/verify` 5 per 10 min, `POST /mailboxes` and `POST /outbound` 20 per hour each
(429 `rate_limited`). Inbound SMTP: 50 recipients per message, 64 KB of headers, 50 attachments, one copy per chat.

### Outbound moderation
The sender name is fixed at submission. Moderators get the body in the notification (long bodies as `letter.txt`). Pending
letters are denied, and the sender notified, when the mailbox is reassigned, transferred or deleted; approving a letter whose
sender no longer owns the mailbox denies it (409 `mailbox_changed`). All mail is DKIM-signed with `d=<root_domain>`.

### Forwarding to a personal email (one per user)
| Method | Path | Body | Response |
|---|---|---|---|
| GET | `/forwarding` | – | `Forwarding \| null` |
| PUT | `/forwarding` | `{email}` | `Forwarding` (pending; sends a 6-digit code from `no-reply@<root_domain>`) |
| POST | `/forwarding/verify` | `{code}` | `Forwarding` |
| POST | `/forwarding/resend` | – | `Forwarding` |
| DELETE | `/forwarding` | – | 204 |

`Forwarding {email, status: "pending"|"verified", expires_at?}`. Error codes: `invalid_email`, `own_domain` (root domain,
its subdomains, active custom domains), `rate_limited` (HTTP 429), `invalid_code`, `code_expired`, `mail_failed`,
`mailbox_required` (user needs at least one active mailbox). Limits: resend cooldown 60s, 5 sends per user per 24h,
3 per target email per 24h, code TTL 30 min, 5 wrong attempts invalidate the code; only an HMAC of the code is stored;
counters survive DELETE. Inbound mail for a user with a verified forwarding address is delivered to Telegram as before and
also re-sent: `From: "<original sender> via acnet" <no-reply@root>`, `Reply-To: original sender`, header `X-Acnet-Forwarded`,
DKIM-signed, attachments included. Forwarding runs in a bounded background task; its failure never fails or delays SMTP.
Inbound mail already carrying `X-Acnet-Forwarded` is not forwarded again. Without a valid DKIM signature aligned with the
`From` domain the copy starts with a one-line "sender not verified" notice. A dropped or failed forward (60 s limit) is
reported to the user in Telegram, at most once an hour.

### Admins
*Owners* = env `ADMIN_IDS`. *Recipients* = extra Telegram user ids stored (`admin_recipients`), managed only by
owners in the admin web. Owners and recipients receive every admin notification with its inline buttons and may decide them
from Telegram; removal revokes immediately. Only owners may use the admin web and `/admin`.

### Admin web login
Owner sends `/admin` to the bot (private chat) → link `<admin_url>/#token=<t>` (random 256-bit, single use, 5 min, stored
hashed) → SPA removes the fragment and POSTs it → cookie `acnet_admin` (HttpOnly, Secure, SameSite=Strict, Path=/api/v1/admin,
12h, stored hashed; env `ADMIN_COOKIE_SECURE=0` only for local http). Every non-GET admin request needs header
`X-Acnet-Admin: 1`, and an `Origin` header, when present, must equal `brand.admin_url` (env `ADMIN_ORIGIN` overrides).
Ownership is re-checked on each request. Token exchange is rate limited.

### Admin API (prefix `/api/v1/admin`; 401 `unauthorized`, 403 `forbidden`)
`UserRef {id, telegram_id, name}` (name = display or original name, may be "").
| Method | Path | Body | Response |
|---|---|---|---|
| POST | `/session` | `{token}` | `{telegram_id}` + cookie |
| GET | `/session` | – | `{telegram_id}` |
| DELETE | `/session` | – | 204 |
| GET | `/summary` | – | `{institutions, mailboxes, transfers, outbound, domains, users}` (first five = pending counts, users = total) |
| GET | `/institutions?status=` | – | `[{id,name,provider,source_host?,status,domain?,created_at,users}]`; `source_host` = HEMIS host that vouched for the institution |
| POST | `/institutions/{id}/domain` | `{slug}` | institution (errors `invalid_slug`, `reserved_slug`, `slug_taken`) |
| POST | `/institutions/{id}/reject` | – | institution |
| GET | `/mailboxes?status=&q=&limit=&offset=` | – | `{items:[{id,address?,local_part,domain?,kind,status,created_at,owner:UserRef,institution_name}], total}`; while `pending_admin`, `domain`/`address` are what approval will give |
| POST | `/mailboxes/{id}/decide` | `{approve}` | mailbox row |
| POST | `/mailboxes/{id}/reassign` | `{telegram_id}` | mailbox row. Target must be a verified user of the same institution (`user_not_found`, `other_institution`); open transfers and pending letters of the mailbox are denied; both users notified |
| GET | `/transfers?status=` | – | `[{id,address,from:UserRef,to:UserRef,message?,owner_decision,admin_decision,status,created_at}]` |
| POST | `/transfers/{id}/decide` | `{approve}` | transfer row |
| GET | `/outbound?status=` | – | `[{id,mailbox_address,sender:UserRef,to,subject,body,files:[{name,size}],status,created_at}]` |
| POST | `/outbound/{id}/decide` | `{approve}` | outbound row (atomic claim; second decision → 409 `already_decided`) |
| GET | `/domains?status=` | – | `[{id,domain,scope,status,owner:UserRef,created_at}]` |
| POST | `/domains/{id}/decide` | `{approve}` | domain row |
| GET | `/users?q=&limit=&offset=` | – | `{items:[{id,telegram_id,name,verified,provider?,institution_name?,addresses:[str]}], total}`; `q` matches telegram id, name, address |
| GET | `/recipients` | – | `[{telegram_id,label,owner:bool,added_at?}]` |
| POST | `/recipients` | `{telegram_id, label?}` | the recipient. Sends a test message first; fails `unreachable` if the bot cannot message that id |
| DELETE | `/recipients/{telegram_id}` | – | 204 (owners cannot be removed: `is_owner`) |

`status` filters take the domain enum values; omitted = all, newest first. `limit` defaults 50, max 200.

### Deploy
One image `ghcr.io/acnetuz/acnet` (root `Dockerfile`), one container: the backend process also serves the built
`site/`, `webapp/` and `admin/` by Host (`brand.app_url` -> mini app, `brand.admin_url` -> admin, else site). Admin calls
same-origin `/api/v1/admin/*`. Caddy returns 404 for `/api/*` on the site and custom domains. Data is SQLite on the
`acnet-data` volume. Uptime Kuma (`status.acnet.uz`, public status page only, rest behind basic auth) is optional via
`compose.status.yaml`. Backend port 8000 is not published; `/api/v1/internal/*` is not reachable through Caddy;
`SMTP_ENABLED=1` in compose.
