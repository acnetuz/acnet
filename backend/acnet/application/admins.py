"""Use cases: admin web login and the Telegram recipients of admin notifications."""

from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import timedelta

from acnet.application.context import Deps, is_owner, require_owner
from acnet.domain.admin import AdminGrant, AdminRecipient
from acnet.domain.errors import Conflict, NotFound, Unauthorized, ValidationFailed

log = logging.getLogger(__name__)

TOKEN_TTL = timedelta(minutes=5)
SESSION_TTL = timedelta(hours=12)
SECRET_BYTES = 32
MAX_LABEL_LEN = 64
MAX_TELEGRAM_ID = 2**52  # Telegram guarantees ids fit 52 bits; groups and channels are negative


def _key(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8", "replace")).hexdigest()


class AdminLogin:
    """`/admin` link token (single use) → web session. Only SHA-256 digests are stored."""

    def __init__(self, deps: Deps) -> None:
        self._d = deps

    async def issue_link(self, telegram_id: int) -> str:
        require_owner(self._d, telegram_id)
        token = secrets.token_urlsafe(SECRET_BYTES)
        await self._d.admin_tokens.save(
            AdminGrant(key=_key(token), telegram_id=telegram_id, expires_at=self._d.now() + TOKEN_TTL)
        )
        return f"{self._d.admin_url.rstrip('/')}/#token={token}"

    async def exchange(self, token: str) -> tuple[str, int]:
        """Returns the session secret for the cookie and the owner's Telegram id."""
        telegram_id = self._valid(await self._d.admin_tokens.take(_key(token)))
        session = secrets.token_urlsafe(SECRET_BYTES)
        await self._d.admin_sessions.save(
            AdminGrant(key=_key(session), telegram_id=telegram_id, expires_at=self._d.now() + SESSION_TTL)
        )
        return session, telegram_id

    async def authenticate(self, session: str) -> int:
        return self._valid(await self._d.admin_sessions.get(_key(session)))

    async def logout(self, session: str) -> None:
        await self._d.admin_sessions.take(_key(session))

    def _valid(self, grant: AdminGrant | None) -> int:
        # Expiry is checked here because Mongo's TTL monitor deletes with a delay.
        if grant is None or grant.expires_at <= self._d.now() or not is_owner(self._d, grant.telegram_id):
            raise Unauthorized("sign in again with /admin")
        return grant.telegram_id


class ManageRecipients:
    def __init__(self, deps: Deps) -> None:
        self._d = deps

    async def add(self, owner_telegram_id: int, telegram_id: int, label: str | None = None) -> AdminRecipient:
        require_owner(self._d, owner_telegram_id)
        if not 0 < telegram_id < MAX_TELEGRAM_ID:
            raise ValidationFailed("not a telegram user id", code="invalid_telegram_id")
        clean_label = (label or "").strip()
        if len(clean_label) > MAX_LABEL_LEN:
            raise ValidationFailed("label too long", code="label_too_long")
        if is_owner(self._d, telegram_id):
            raise Conflict("owners already receive everything", code="is_owner")

        user = await self._d.users.get_by_telegram_id(telegram_id)
        locale = user.locale if user is not None else self._d.default_locale
        text = self._d.translate(locale, "admin.recipient_added", brand=self._d.brand_name)
        try:
            await self._d.notifier.send(telegram_id, text)
        except Exception as exc:
            log.warning("test message to recipient %s failed: %s", telegram_id, type(exc).__name__)
            raise ValidationFailed("the bot cannot message this user", code="unreachable") from exc

        existing = await self._d.admin_recipients.get(telegram_id)
        recipient = AdminRecipient(
            telegram_id=telegram_id,
            label=clean_label,
            added_at=existing.added_at if existing is not None else self._d.now(),
        )
        await self._d.admin_recipients.save(recipient)
        return recipient

    async def remove(self, owner_telegram_id: int, telegram_id: int) -> None:
        require_owner(self._d, owner_telegram_id)
        if is_owner(self._d, telegram_id):
            raise Conflict("owners cannot be removed", code="is_owner")
        if not await self._d.admin_recipients.delete(telegram_id):
            raise NotFound("recipient not found")
