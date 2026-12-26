<p align="center">
  <img src="misc/images/banner.png" alt="acnet.uz — free institutional email" width="100%">
</p>

# acnet.uz

[![CI](https://github.com/acnetuz/acnet/actions/workflows/ci.yml/badge.svg)](https://github.com/acnetuz/acnet/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-14213D.svg)](LICENSE)

Free institutional email for schools, lyceums, technical schools, colleges and universities in Uzbekistan.

Students and staff verify once through their institution's system (Kundalik / eMaktab, EMIS or HEMIS) inside the Telegram mini app and receive an address on their institution's domain, for example `first.last@200maktab.acnet.uz`. Mail has no storage: inbound letters are relayed to the owner's Telegram chat by the bot. Outbound letters go through administrator moderation.

## What it does

- **Verification** of a user against a supported identity provider. Credentials live only in memory for the duration of one call and are never stored or logged.
- **Institutions** get a slug and a domain `<slug>.acnet.uz` after an administrator confirms them.
- **Personal and custom mailboxes**, with transfers between owners and administrator approval where required.
- **Inbound relay**: SMTP on port 25 accepts mail only for active mailboxes and forwards text and attachments to Telegram.
- **Outbound**: mini app → administrator moderation → direct delivery to the recipient's MX with DKIM.
- **Custom domains** via MX and TXT verification, followed by administrator approval.
- Interface in seven languages: `uz`, `ru`, `en`, `kaa`, `tg`, `kk`, `ky`.

## Architecture

```mermaid
flowchart LR
    U[User in Telegram] -->|mini app| W[webapp<br/>Vite + React]
    U -->|bot chat| T[Telegram Bot API]
    W -->|/api/v1 + initData| B[backend<br/>FastAPI + aiogram]
    T -->|webhook| B
    S[Sender on the Internet] -->|SMTP :25| B
    B -->|relay inbound| T
    B -->|DKIM, direct MX| R[Recipient MX]
    B --> M[(MongoDB)]
    B -->|providers| P[Kundalik / EMIS / HEMIS]
    C[Caddy] --> W
    C --> X[site<br/>Astro]
    C --> A[admin<br/>Vite + React]
    C --> K[Uptime Kuma<br/>status page]
    C -->|/api| B
```

## Monorepo layout

| Path | Contents |
|---|---|
| `backend/` | Python 3.12, uv, package `acnet`: domain, application, infrastructure, interfaces (HTTP, bot, SMTP) |
| `webapp/` | Telegram Mini App (Vite, React, TypeScript, Tailwind) |
| `site/` | Public website `acnet.uz` (Astro, React islands, Tailwind) |
| `admin/` | Admin website `admin.acnet.uz` (Vite, React, TypeScript, Tailwind) |
| `brand/` | HTML sources for icon, banner, og image and bot photo, rendered with headless Chromium |
| `config/botconfig.json` | All brand strings, bot username, domains, colors, providers and limits |
| `legal/` | Terms of Service and Privacy Policy, `tos.<lang>.md`, `privacy.<lang>.md` |
| `frontend/` | Dockerfile and nginx config: one image serving `site/`, `webapp/` and `admin/` |
| `deploy/` | `compose.yaml` and `Caddyfile` for self-hosting |
| `docs/` | Contract, self-hosting, custom domains, providers, administration |

## Quick start

Requirements: Docker with Compose, a domain with DNS you control, and a Telegram bot token.

```bash
git clone https://github.com/acnetuz/acnet.git
cd acnet/deploy
cp .env.example .env   # fill in BOT_TOKEN, WEBHOOK_SECRET, ADMIN_IDS, KUMA_BASIC_AUTH_HASH, DOMAIN values
docker compose up -d
```

For a full production setup (DNS, wildcard certificate, port 25, SPF/DKIM/DMARC, BotFather) follow [docs/selfhost.md](docs/selfhost.md).

### Local development

```bash
# backend
cd backend && uv sync && uv run pytest

# webapp and site
cd webapp && bun install && bun test && bun run build
cd site && bun install && bun test && bun run build
cd admin && bun install && bun run build
```

## Configuration

- **`config/botconfig.json`** holds everything brand-specific: names, domains, bot username, colors, icon and banner paths, enabled providers, reserved slugs and limits. Nothing brand-specific is hardcoded in code. Fork the file to rebrand.
- **Environment variables** (backend) are listed in [`deploy/.env.example`](deploy/.env.example): `BOT_TOKEN`, `WEBHOOK_SECRET`, `ADMIN_IDS`, `MONGO_URL`, `MONGO_DB`, `PUBLIC_API_URL`, `CONFIG_PATH`, `LEGAL_DIR`, `DKIM_SELECTOR`, `DKIM_PRIVATE_KEY_PATH`, `SMTP_LISTEN_PORT`, `SMTP_HOSTNAME`, and the provider base URLs.
- **Legal texts** in `legal/` are served by the API and the site. Edit them for your jurisdiction and operator before going live.

## Documentation

- [docs/selfhost.md](docs/selfhost.md): running your own instance
- [docs/custom-domains.md](docs/custom-domains.md): verifying an institution's own domain
- [docs/sso-and-providers.md](docs/sso-and-providers.md): adding an identity provider
- [docs/admin.md](docs/admin.md): administrator flows in Telegram and the admin website
- [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)

## License

MIT. See [LICENSE](LICENSE).
