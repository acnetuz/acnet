# Contributing to acnet.uz

Thank you for helping. Read [docs/contract.md](docs/contract.md) first: it describes the architecture, the API and the domain rules that the code must follow.

## Ground rules

- Brand strings, domains, colors and provider lists belong in `config/botconfig.json`. Do not hardcode them.
- Application code depends only on ports in `backend/acnet/application/ports.py`. Infrastructure implements them.
- Credentials from identity providers are never stored or logged.
- Mail bodies are never stored. Telegram `file_id`s are stored, file contents are not.
- Every user-facing string exists in all seven languages: `uz`, `ru`, `en`, `kaa`, `tg`, `kk`, `ky`.

## Workflow

1. Open an issue first for anything larger than a typo fix.
2. Write tests before the code (TDD). Backend tests use `pytest` with `respx` for HTTP providers; mock-only tests do not replace an integration check against a real database (SQLite in `tests/unit/test_sqlite_store.py`; MongoDB tests run when `MONGO_URL` is set).
3. Keep commits focused: one logical change per commit, with a conventional message (`feat:`, `fix:`, `docs:`, `chore:`, `ci:`).
4. Make sure the checks pass locally:
   - `cd backend && uv run pytest`
   - `cd webapp && bun test && bun run build`
   - `cd site && bun test && bun run build`
5. Open a pull request using the template. Describe what changed and why, and how you verified it.

## Style

- `.editorconfig` defines indentation and line endings.
- Python: formatted and linted with the project's configured tools; type hints on public functions.
- Markdown: surgical edits; keep existing sections and order.

## Legal texts

Changes to `legal/*.md` need review by a maintainer. Translations should keep the same structure across languages.

## License

By contributing you agree that your contribution is licensed under the MIT License.
