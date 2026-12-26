"""Use cases: forwarding inbound mail to one confirmed personal address per user."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import secrets
from collections.abc import Sequence

from acnet.application.context import Deps, Notify, new_id, require_verified
from acnet.application.ports import OutgoingMail
from acnet.application.rate_limit import RateLimiter
from acnet.domain.custom_domain import CustomDomainStatus
from acnet.domain.email import is_email, parse_email, target_key
from acnet.domain.errors import InvalidState, NotFound, RateLimited, ValidationFailed
from acnet.domain.forwarding import (
    CODE_TTL,
    MAX_ATTEMPTS,
    MAX_SENDS_PER_TARGET,
    MAX_SENDS_PER_USER,
    RESEND_COOLDOWN,
    SEND_WINDOW,
    Forwarding,
    ForwardingSend,
)
from acnet.domain.user import User

log = logging.getLogger(__name__)

FORWARDED_HEADER = "X-Acnet-Forwarded"
CODE_MAIL_TIMEOUT = 45.0


def no_reply(deps: Deps) -> str:
    return f"no-reply@{deps.root_domain}"


class ManageForwarding:
    """Set, confirm, resend and remove. One instance per process: it serializes the send limits."""

    def __init__(self, deps: Deps) -> None:
        self._d = deps
        self._limits_lock = asyncio.Lock()

    async def get(self, telegram_id: int) -> Forwarding | None:
        user = await self._d.users.get_by_telegram_id(telegram_id)
        return await self._d.forwarding.get(user.id) if user is not None else None

    async def set(self, telegram_id: int, email: str) -> Forwarding:
        user = await require_verified(self._d, telegram_id)
        address = parse_email(email)
        await self._reject_own_domain(address.rpartition("@")[2])
        if not await self._d.mailboxes.owns_active(user.id):
            raise InvalidState("an active mailbox is required", code="mailbox_required")
        current = await self._d.forwarding.get(user.id)
        if current is not None and current.is_verified and current.email == address:
            return current
        return await self._send_code(user, address)

    async def resend(self, telegram_id: int) -> Forwarding:
        user = await require_verified(self._d, telegram_id)
        current = await self._require(user)
        if current.is_verified:
            return current
        return await self._send_code(user, current.email)

    async def verify(self, telegram_id: int, code: str) -> Forwarding:
        user = await require_verified(self._d, telegram_id)
        current = await self._require(user)
        if current.is_verified:
            return current
        # The attempt is spent before comparing, so parallel guesses cannot exceed the limit.
        attempt = await self._d.forwarding.take_attempt(user.id, max_attempts=MAX_ATTEMPTS)
        if attempt is None or attempt.expires_at is None or attempt.expires_at <= self._d.now():
            raise ValidationFailed("code expired", code="code_expired")
        given = self._hash(user.id, attempt.email, code.strip())
        if not hmac.compare_digest(given, attempt.code_hash or ""):
            raise ValidationFailed("wrong code", code="invalid_code")
        confirmed = await self._d.forwarding.confirm(user.id, code_hash=given)
        if confirmed is None:
            raise ValidationFailed("code was replaced", code="code_expired")
        return confirmed

    async def remove(self, telegram_id: int) -> None:
        user = await self._d.users.get_by_telegram_id(telegram_id)
        if user is not None:
            await self._d.forwarding.delete(user.id)

    async def _require(self, user: User) -> Forwarding:
        current = await self._d.forwarding.get(user.id)
        if current is None:
            raise NotFound("no forwarding address")
        return current

    async def _reject_own_domain(self, domain: str) -> None:
        root = self._d.root_domain
        custom = await self._d.custom_domains.find_open_by_domain(domain)
        if (
            domain == root
            or domain.endswith("." + root)
            or (custom is not None and custom.status is CustomDomainStatus.ACTIVE)
        ):
            raise ValidationFailed("address is served by this service", code="own_domain")

    async def _send_code(self, user: User, email: str) -> Forwarding:
        await self._reserve_send(user.id, target_key(email))
        code = f"{secrets.randbelow(1_000_000):06d}"
        mail = OutgoingMail(
            sender=no_reply(self._d),
            sender_name=self._d.brand_name,
            to=[email],
            subject=self._d.translate(user.locale, "forwarding.code_subject", brand=self._d.brand_name, code=code),
            body=self._d.translate(
                user.locale,
                "forwarding.code_body",
                brand=self._d.brand_name,
                code=code,
                minutes=int(CODE_TTL.total_seconds() // 60),
            ),
        )
        try:
            async with asyncio.timeout(CODE_MAIL_TIMEOUT):
                await self._d.mail.send(mail)
        except Exception as exc:
            log.warning("forwarding code mail failed: %s", type(exc).__name__)
            raise ValidationFailed("could not deliver the code", code="mail_failed") from exc
        # Stored only after delivery: a failed send keeps the previous address or code working.
        forwarding = Forwarding(
            user_id=user.id,
            email=email,
            code_hash=self._hash(user.id, email, code),
            expires_at=self._d.now() + CODE_TTL,
        )
        await self._d.forwarding.save(forwarding)
        return forwarding

    async def _reserve_send(self, user_id: str, target: str) -> None:
        """Failed sends count too: the limits protect the target inbox and our sending reputation."""
        async with self._limits_lock:
            now = self._d.now()
            recent = await self._d.forwarding.sends_since(now - SEND_WINDOW, user_id=user_id, target=target)
            own = [s for s in recent if s.user_id == user_id]
            if (
                len(own) >= MAX_SENDS_PER_USER
                or sum(1 for s in recent if s.target == target) >= MAX_SENDS_PER_TARGET
                or any(s.at > now - RESEND_COOLDOWN for s in own)
            ):
                raise RateLimited("too many codes, try again later")
            await self._d.forwarding.record_send(ForwardingSend(id=new_id(), user_id=user_id, target=target, at=now))

    def _hash(self, user_id: str, email: str, code: str) -> str:
        return hmac.new(self._d.secret, f"{user_id}\n{email}\n{code}".encode(), hashlib.sha256).hexdigest()


class ForwardInbound:
    """Re-sends one delivered inbound letter to its owner's verified personal address, if any."""

    def __init__(self, deps: Deps) -> None:
        self._d = deps
        self._notify = Notify(deps)
        self._drop_notices = RateLimiter(limit=1, window_seconds=3600)

    async def enabled_for(self, telegram_id: int) -> bool:
        return await self._target(telegram_id) is not None

    async def __call__(
        self,
        telegram_id: int,
        *,
        sender: str,
        subject: str,
        text: str,
        attachments: Sequence[tuple[str, bytes]] = (),
        raw: bytes = b"",
    ) -> bool:
        target = await self._target(telegram_id)
        if target is None:
            return False
        user, email = target
        # Our signature vouches for the forwarded copy, so an unproven sender is called out in the text.
        if not await self._d.sender_verified(raw, sender):
            notice = self._d.translate(user.locale, "forwarding.unverified_sender", sender=sender)
            text = f"{notice}\n\n{text}"
        await self._d.mail.send(
            OutgoingMail(
                sender=no_reply(self._d),
                sender_name=f"{sender} via {self._d.brand_short_name}",
                to=[email],
                subject=subject,
                body=text,
                attachments=attachments,
                reply_to=sender if is_email(sender) else None,
                headers=((FORWARDED_HEADER, "1"),),
            )
        )
        return True

    async def report_drop(self, telegram_id: int, *, sender: str, subject: str) -> None:
        """At most one notice per hour: the letters themselves are all in the chat already."""
        target = await self._target(telegram_id)
        if target is None:
            return
        user, email = target
        try:
            self._drop_notices.hit(user.id)
        except RateLimited:
            return
        await self._notify.user(
            user, telegram_id, "forwarding.dropped", sender=sender, subject=subject[:200], email=email
        )

    async def _target(self, telegram_id: int) -> tuple[User, str] | None:
        user = await self._d.users.get_by_telegram_id(telegram_id)
        forwarding = await self._d.forwarding.get(user.id) if user is not None else None
        return (user, forwarding.email) if forwarding is not None and forwarding.is_verified else None
