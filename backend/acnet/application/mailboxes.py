"""Use cases: mailbox requests (rules 3-5), transfers, admin mailbox decisions, inbound routing (rule 7)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Literal

from acnet.application.context import (
    Deps,
    Notify,
    display_name,
    new_id,
    require_admin,
    require_owner,
    require_verified,
)
from acnet.domain.custom_domain import CustomDomainStatus, DomainScope
from acnet.domain.errors import AlreadyDecided, Conflict, DuplicateRecord, Forbidden, InvalidState, NotFound, ValidationFailed
from acnet.domain.institution import InstitutionStatus
from acnet.domain.mailbox import Mailbox, MailboxKind, MailboxStatus
from acnet.domain.names import RESERVED_LOCAL_KEYS, local_key, normalize_local_part, personal_local_part
from acnet.domain.outbound import OutboundStatus
from acnet.domain.transfer import Transfer
from acnet.domain.user import User

MAX_MESSAGE_LEN = 500


@dataclass(frozen=True, slots=True)
class MailboxRequestResult:
    mailbox: Mailbox | None = None
    transfer: Transfer | None = None


@dataclass(frozen=True, slots=True)
class Recipient:
    """Where inbound mail goes. `mailbox` is None for a personal custom domain's catch-all."""

    mailbox: Mailbox | None
    owner_telegram_id: int


class RequestMailbox:
    def __init__(self, deps: Deps) -> None:
        self._d = deps
        self._notify = Notify(deps)

    async def __call__(
        self,
        telegram_id: int,
        *,
        kind: Literal["personal", "custom"],
        local_part: str | None = None,
        message: str | None = None,
    ) -> MailboxRequestResult:
        user = await require_verified(self._d, telegram_id)
        institution = await self._d.institutions.get(user.institution_id or "")
        if institution is None or institution.status is InstitutionStatus.REJECTED:
            raise Forbidden("institution rejected", code="institution_rejected")
        if message is not None and len(message) > MAX_MESSAGE_LEN:
            raise ValidationFailed("message too long", code="message_too_long")

        mailbox_kind = MailboxKind(kind)
        if mailbox_kind is MailboxKind.PERSONAL:
            if user.display_name is None:
                raise ValidationFailed("display name missing", code="invalid_name")
            local = personal_local_part(user.display_name.first, user.display_name.last)
        else:
            if not local_part:
                raise ValidationFailed("local part required", code="invalid_local_part")
            local = normalize_local_part(local_part)
            if await self._d.mailboxes.count_custom_by_owner(user.id) >= self._d.limits.custom_mailboxes_per_user:
                raise Conflict("custom mailbox limit reached", code="custom_limit")

        if local_key(local) in RESERVED_LOCAL_KEYS:
            raise ValidationFailed("reserved address", code="reserved_local_part")

        existing = await self._d.mailboxes.find_open(institution.id, local)
        if existing is not None:
            if existing.owner_id == user.id:
                raise Conflict("mailbox already yours", code="already_yours")
            return MailboxRequestResult(transfer=await self._request_transfer(user, existing, message))

        # Rule 3: unchanged display name auto-approves; a changed name, and every custom mailbox, needs admin.
        auto = mailbox_kind is MailboxKind.PERSONAL and user.name_unchanged
        mailbox = Mailbox(
            id=new_id(),
            owner_id=user.id,
            institution_id=institution.id,
            local_part=local,
            kind=mailbox_kind,
            status=MailboxStatus.PENDING_ADMIN,
            created_at=self._d.now(),
        )
        if auto:
            mailbox = mailbox.approve_by_admin(institution_domain=institution.domain)
            await self._d.mailboxes.save(mailbox)
            key = "user.mailbox_active" if mailbox.is_active else "user.mailbox_pending_domain"
            await self._notify_owner(user, key, address=_addr(mailbox))
            return MailboxRequestResult(mailbox=mailbox)

        await self._d.mailboxes.save(mailbox)
        address = _addr(mailbox, institution.domain)
        await self._notify_owner(user, "user.mailbox_pending_admin", address=address)
        await self._notify.admins(
            "admin.mailbox_request",
            buttons=[[("btn.approve", f"mbx:approve:{mailbox.id}"), ("btn.deny", f"mbx:deny:{mailbox.id}")]],
            address=address,
            kind=mailbox_kind.value,
            requester_name=display_name(user),
            mailbox_id=mailbox.id,
        )
        return MailboxRequestResult(mailbox=mailbox)

    async def _request_transfer(self, requester: User, mailbox: Mailbox, message: str | None) -> Transfer:
        if not mailbox.is_active:
            raise Conflict("address is awaiting approval", code="address_pending")
        owner = await self._d.users.get_by_id(mailbox.owner_id)
        if owner is None:
            raise NotFound("owner not found")
        if any(t.to_user_id == requester.id for t in await self._d.transfers.list_open_by_mailbox(mailbox.id)):
            raise Conflict("transfer already requested", code="transfer_pending")
        transfer = Transfer(
            id=new_id(),
            mailbox_id=mailbox.id,
            address=mailbox.address or mailbox.local_part,
            from_user_id=owner.id,
            to_user_id=requester.id,
            created_at=self._d.now(),
            message=message or None,
        )
        try:
            await self._d.transfers.save(transfer)
        except DuplicateRecord as exc:
            raise Conflict("transfer already requested", code="transfer_pending") from exc
        text = message or ""
        await self._notify.user(
            owner,
            owner.telegram_id,
            "transfer.to_owner",
            buttons=[[("btn.accept", f"trf:accept:{transfer.id}"), ("btn.decline", f"trf:decline:{transfer.id}")]],
            address=transfer.address,
            requester_name=display_name(requester),
            message=text,
        )
        await self._notify.admins(
            "transfer.to_admin",
            buttons=[[("btn.approve", f"trf:approve:{transfer.id}"), ("btn.deny", f"trf:deny:{transfer.id}")]],
            address=transfer.address,
            requester_name=display_name(requester),
            message=text,
        )
        return transfer

    async def _notify_owner(self, user: User, key: str, **params: object) -> None:
        await self._notify.user(user, user.telegram_id, key, **params)


class DeleteMailbox:
    def __init__(self, deps: Deps) -> None:
        self._d = deps
        self._notify = Notify(deps)

    async def __call__(self, telegram_id: int, mailbox_id: str) -> None:
        user = await require_verified(self._d, telegram_id)
        mailbox = await self._owned(user, mailbox_id)
        await self._d.mailboxes.delete(mailbox.id)
        await _release(self._d, self._notify, mailbox.id)

    async def _owned(self, user: User, mailbox_id: str) -> Mailbox:
        mailbox = await self._d.mailboxes.get(mailbox_id)
        if mailbox is None:
            raise NotFound("mailbox not found")
        if mailbox.owner_id != user.id:
            raise Forbidden("not your mailbox")
        return mailbox


class RespondTransfer:
    """Owner side of rule 5."""

    def __init__(self, deps: Deps) -> None:
        self._d = deps
        self._notify = Notify(deps)

    async def __call__(self, telegram_id: int, transfer_id: str, accept: bool) -> Transfer:
        user = await require_verified(self._d, telegram_id)
        transfer = await self._d.transfers.get(transfer_id)
        if transfer is None:
            raise NotFound("transfer not found")
        if transfer.from_user_id != user.id:
            raise Forbidden("not the current owner")
        transfer = await _decide(self._d, transfer, lambda t: t.owner_respond(accept))
        if not accept:
            await _notify_user_id(self._d, self._notify, transfer.to_user_id, "transfer.denied", address=transfer.address)
            return transfer
        return await _complete_if_ready(self._d, self._notify, transfer)


class DecideTransfer:
    """Admin side of rule 5."""

    def __init__(self, deps: Deps) -> None:
        self._d = deps
        self._notify = Notify(deps)

    async def __call__(self, admin_telegram_id: int, transfer_id: str, approve: bool) -> Transfer:
        await require_admin(self._d, admin_telegram_id)
        transfer = await self._d.transfers.get(transfer_id)
        if transfer is None:
            raise NotFound("transfer not found")
        transfer = await _decide(self._d, transfer, lambda t: t.admin_decide(approve))
        if not approve:
            await _notify_user_id(self._d, self._notify, transfer.to_user_id, "transfer.denied", address=transfer.address)
            return transfer
        return await _complete_if_ready(self._d, self._notify, transfer)


class DecideMailbox:
    def __init__(self, deps: Deps) -> None:
        self._d = deps
        self._notify = Notify(deps)

    async def __call__(self, admin_telegram_id: int, mailbox_id: str, approve: bool) -> Mailbox:
        await require_admin(self._d, admin_telegram_id)
        mailbox = await self._d.mailboxes.get(mailbox_id)
        if mailbox is None:
            raise NotFound("mailbox not found")
        owner = await self._d.users.get_by_id(mailbox.owner_id)
        if not approve:
            mailbox = mailbox.deny()
            await self._claim(mailbox)
            await _notify_owner(self._notify, owner, "user.mailbox_denied", address=_addr(mailbox))
            return mailbox
        institution = await self._d.institutions.get(mailbox.institution_id)
        mailbox = mailbox.approve_by_admin(
            institution_domain=institution.domain if institution and institution.is_active else None
        )
        await self._claim(mailbox)
        key = "user.mailbox_active" if mailbox.is_active else "user.mailbox_pending_domain"
        await _notify_owner(self._notify, owner, key, address=_addr(mailbox))
        return mailbox

    async def _claim(self, decided: Mailbox) -> None:
        if not await self._d.mailboxes.replace_if(decided, status=MailboxStatus.PENDING_ADMIN):
            raise AlreadyDecided("mailbox already decided")


class ReassignMailbox:
    """Owner-only: moves an open mailbox to another verified user of the same institution at once."""

    def __init__(self, deps: Deps) -> None:
        self._d = deps
        self._notify = Notify(deps)

    async def __call__(self, owner_telegram_id: int, mailbox_id: str, target_telegram_id: int) -> Mailbox:
        require_owner(self._d, owner_telegram_id)
        mailbox = await self._d.mailboxes.get(mailbox_id)
        if mailbox is None:
            raise NotFound("mailbox not found")
        if not mailbox.is_open:
            raise InvalidState("mailbox was denied", code="mailbox_denied")
        target = await self._d.users.get_by_telegram_id(target_telegram_id)
        if target is None or not target.verified:
            raise NotFound("no verified user with this telegram id", code="user_not_found")
        if target.institution_id != mailbox.institution_id:
            raise Conflict("user belongs to another institution", code="other_institution")
        if target.id == mailbox.owner_id:
            raise Conflict("user already owns this mailbox", code="already_owner")
        previous_id = mailbox.owner_id
        if not await self._d.mailboxes.change_owner(mailbox.id, from_owner=previous_id, to_owner=target.id):
            raise InvalidState("mailbox changed meanwhile", code="mailbox_changed")

        await _release(self._d, self._notify, mailbox.id, new_owner_id=target.id)
        address = _addr(mailbox)
        await _notify_user_id(self._d, self._notify, previous_id, "user.mailbox_moved_away", address=address)
        await _notify_owner(self._notify, target, "user.mailbox_assigned", address=address)
        return await self._d.mailboxes.get(mailbox.id) or replace(mailbox, owner_id=target.id)


class ResolveRecipient:
    """Inbound routing (rule 7).

    Dots and `+tag` in the local part are ignored, as in Gmail.
    `<local>@<institution domain>` reaches an active mailbox on an active institution. An ACTIVE custom
    domain reaches `<local>` of its institution's mailbox (institution scope) or every local part of
    its owner's personal chat (personal scope). Anything else is unrouted (None).
    """

    def __init__(self, deps: Deps) -> None:
        self._d = deps

    async def __call__(self, address: str) -> Recipient | None:
        local, sep, domain = address.strip().lower().rpartition("@")
        if not sep or not local or not domain:
            return None
        mailbox = await self._d.mailboxes.find_by_address(local, domain)
        if mailbox is not None:
            institution = await self._d.institutions.get(mailbox.institution_id)
            if institution is None or not institution.is_active or institution.domain != domain:
                return None
            return await self._recipient_for(mailbox)

        custom = await self._d.custom_domains.find_open_by_domain(domain)
        if custom is None or custom.status is not CustomDomainStatus.ACTIVE:
            return None
        if custom.scope is DomainScope.PERSONAL:
            owner = await self._d.users.get_by_id(custom.owner_id)
            return None if owner is None else Recipient(mailbox=None, owner_telegram_id=owner.telegram_id)
        if custom.institution_id is None:
            return None
        institution = await self._d.institutions.get(custom.institution_id)
        if institution is None or not institution.is_active or institution.domain is None:
            return None
        mailbox = await self._d.mailboxes.find_by_address(local, institution.domain)
        if mailbox is None or not mailbox.is_active:
            return None
        return await self._recipient_for(mailbox)

    async def _recipient_for(self, mailbox: Mailbox) -> Recipient | None:
        owner = await self._d.users.get_by_id(mailbox.owner_id)
        if owner is None:
            return None
        return Recipient(mailbox=mailbox, owner_telegram_id=owner.telegram_id)


def _addr(mailbox: Mailbox, institution_domain: str | None = None) -> str:
    return mailbox.address or f"{mailbox.local_part}@{institution_domain or '…'}"


async def _notify_owner(notify: Notify, owner: User | None, key: str, **params: object) -> None:
    if owner is not None:
        await notify.user(owner, owner.telegram_id, key, **params)


async def _notify_user_id(deps: Deps, notify: Notify, user_id: str, key: str, **params: object) -> None:
    user = await deps.users.get_by_id(user_id)
    if user is not None:
        await notify.user(user, user.telegram_id, key, **params)


async def _decide(deps: Deps, transfer: Transfer, change: Callable[[Transfer], Transfer]) -> Transfer:
    """Atomically applies one decision. The owner and an admin may decide at the same moment, so a lost
    race re-reads and re-applies; `change` raises AlreadyDecided when this very decision was taken."""
    while True:
        decided = change(transfer)
        if await deps.transfers.replace_if(decided, previous=transfer):
            return decided
        current = await deps.transfers.get(transfer.id)
        if current is None:
            raise NotFound("transfer not found")
        transfer = current


async def _complete_if_ready(deps: Deps, notify: Notify, transfer: Transfer) -> Transfer:
    # Only the caller whose decision was stored last sees both sides agreed, so this runs once.
    if not transfer.ready_to_complete:
        return transfer
    moved = await deps.mailboxes.change_owner(
        transfer.mailbox_id, from_owner=transfer.from_user_id, to_owner=transfer.to_user_id
    )
    if not moved:
        await deps.transfers.replace_if(transfer.cancel(), previous=transfer)
        await _notify_user_id(deps, notify, transfer.to_user_id, "transfer.denied", address=transfer.address)
        raise InvalidState("mailbox changed owner", code="transfer_stale")
    completed = transfer.complete()
    await deps.transfers.replace_if(completed, previous=transfer)
    await _notify_user_id(deps, notify, transfer.to_user_id, "transfer.completed", address=transfer.address)
    await _release(deps, notify, transfer.mailbox_id, new_owner_id=transfer.to_user_id)
    return completed


async def _release(deps: Deps, notify: Notify, mailbox_id: str, *, new_owner_id: str | None = None) -> None:
    """The previous owner lost the mailbox: deny their unsent letters and the transfers that name them."""
    for letter in await deps.outbound.list_pending_by_mailbox(mailbox_id):
        if await deps.outbound.replace_if(letter.deny(), status=OutboundStatus.PENDING):
            await _notify_user_id(
                deps, notify, letter.owner_id, "user.outbound_denied", to=letter.to, subject=letter.subject
            )
    for transfer in await deps.transfers.list_open_by_mailbox(mailbox_id):
        try:
            await _decide(deps, transfer, Transfer.cancel)
        except AlreadyDecided:
            continue
        if transfer.to_user_id != new_owner_id:
            await _notify_user_id(deps, notify, transfer.to_user_id, "transfer.denied", address=transfer.address)
