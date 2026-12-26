"""Shared dependencies of use cases and the notification helper."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

from acnet.application.ports import (
    Background,
    Button,
    DnsVerifier,
    IdentityProvider,
    MailSender,
    Notifier,
    SenderAuthenticator,
    Translator,
)
from acnet.application.repositories import (
    AdminGrantRepository,
    AdminRecipientRepository,
    CustomDomainRepository,
    ForwardingRepository,
    InstitutionRepository,
    MailboxRepository,
    OutboundRepository,
    TransferRepository,
    UserRepository,
)
from acnet.domain.errors import Forbidden, NotVerified
from acnet.domain.user import User

log = logging.getLogger(__name__)


def new_id() -> str:
    return uuid.uuid4().hex


def utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class Limits:
    custom_mailboxes_per_user: int = 5
    outbound_max_files: int = 10
    outbound_max_bytes: int = 20_000_000


@dataclass(frozen=True, slots=True)
class Deps:
    users: UserRepository
    institutions: InstitutionRepository
    mailboxes: MailboxRepository
    transfers: TransferRepository
    outbound: OutboundRepository
    custom_domains: CustomDomainRepository
    forwarding: ForwardingRepository
    admin_recipients: AdminRecipientRepository
    admin_tokens: AdminGrantRepository
    admin_sessions: AdminGrantRepository
    notifier: Notifier
    translate: Translator
    identity_providers: Mapping[str, IdentityProvider]
    dns: DnsVerifier
    mail: MailSender
    sender_verified: SenderAuthenticator
    notices: Background  # bulk notifications that must not hold up a request
    source_host: Callable[[str, str], str | None]  # (provider, external institution id) -> host asked
    admin_ids: Sequence[int]  # owners (env ADMIN_IDS); recipients live in `admin_recipients`
    reserved_slugs: frozenset[str]
    root_domain: str
    brand_name: str
    brand_short_name: str
    admin_url: str
    secret: bytes  # keys the HMAC of forwarding codes
    mx_host: str
    languages: frozenset[str]
    default_locale: str
    limits: Limits = field(default_factory=Limits)
    now: Callable[[], datetime] = utcnow


class Notify:
    """Sends localized Telegram messages. Buttons are `(i18n_key, callback_data)` pairs.

    Notifications are best effort: a blocked bot or a Telegram outage is logged and never undoes
    or aborts the use case that already changed state.
    """

    def __init__(self, deps: Deps) -> None:
        self._d = deps

    def _locale(self, user: User | None) -> str:
        return user.locale if user else self._d.default_locale

    def _buttons(
        self, locale: str, rows: Sequence[Sequence[tuple[str, str]]]
    ) -> list[list[Button]]:
        return [[Button(text=self._d.translate(locale, key), callback_data=data) for key, data in row] for row in rows]

    async def user(
        self,
        user: User | None,
        telegram_id: int,
        key: str,
        /,
        *,
        buttons: Sequence[Sequence[tuple[str, str]]] = (),
        **params: object,
    ) -> None:
        locale = self._locale(user)
        try:
            await self._d.notifier.send(
                telegram_id,
                self._d.translate(locale, key, **params),
                self._buttons(locale, buttons),
            )
        except Exception as exc:
            log.warning("telegram notification %s to %s failed: %s", key, telegram_id, type(exc).__name__)

    async def admins(
        self, key: str, /, *, buttons: Sequence[Sequence[tuple[str, str]]] = (), **params: object
    ) -> None:
        chat_ids = await admin_chat_ids(self._d)
        known = {u.telegram_id: u for u in await self._d.users.list_by_telegram_ids(chat_ids)}
        await asyncio.gather(
            *(self.user(known.get(chat_id), chat_id, key, buttons=buttons, **params) for chat_id in chat_ids)
        )


async def admin_chat_ids(deps: Deps) -> list[int]:
    """Everyone who moderates from Telegram: owners first, then the recipients they added."""
    recipients = await deps.admin_recipients.list_all()
    return list(dict.fromkeys([*deps.admin_ids, *(r.telegram_id for r in recipients)]))


def is_owner(deps: Deps, telegram_id: int) -> bool:
    return telegram_id in deps.admin_ids


async def is_admin(deps: Deps, telegram_id: int) -> bool:
    """Read on every call, so removing a recipient revokes the old buttons at once."""
    return is_owner(deps, telegram_id) or await deps.admin_recipients.get(telegram_id) is not None


async def require_admin(deps: Deps, telegram_id: int) -> None:
    if not await is_admin(deps, telegram_id):
        raise Forbidden("admin only", code="forbidden")


def require_owner(deps: Deps, telegram_id: int) -> None:
    if not is_owner(deps, telegram_id):
        raise Forbidden("owner only", code="forbidden")


def display_name(user: User | None) -> str:
    name = (user.display_name or user.original_name) if user is not None else None
    return f"{name.first} {name.last}" if name else ""


async def require_verified(deps: Deps, telegram_id: int) -> User:
    user = await deps.users.get_by_telegram_id(telegram_id)
    if user is None or not user.verified or user.institution_id is None:
        raise NotVerified("verification required")
    return user


__all__ = [
    "Deps",
    "Limits",
    "Notify",
    "admin_chat_ids",
    "display_name",
    "is_admin",
    "is_owner",
    "new_id",
    "require_admin",
    "require_owner",
    "require_verified",
    "utcnow",
]
