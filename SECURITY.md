# Security policy

## Reporting a vulnerability

Please do not open a public issue for security problems.

Send a report to **legal@acnet.uz** with the subject `[security] acnet.uz` (or use GitHub's private vulnerability reporting on the repository). Include:

- a description of the issue and its impact;
- steps to reproduce, or a proof of concept;
- the affected commit, version or deployment.

Do not include real student or staff personal data, credentials or session data in the report. Use placeholders.

We aim to acknowledge reports within 3 working days and to share a remediation plan within 14 days. We will credit reporters who wish to be credited.

## Scope

In scope: the backend, webapp, site, deployment files and the default configuration in this repository.

Out of scope: third-party identity providers (Kundalik, EMIS, HEMIS), Telegram itself, and social engineering of administrators.

## Security notes for operators

- Rotate `BOT_TOKEN` and `WEBHOOK_SECRET` if they leak. Never commit `.env`.
- Keep the `acnet-data` volume (the SQLite database) and its backups readable by the operator only.
- Keep the DKIM private key readable only by the backend user.
