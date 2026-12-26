"""In-memory repositories (tests and local dry runs). Same semantics as the Mongo implementations."""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any

from acnet.application.repositories import LIST_LIMIT
from acnet.domain.admin import AdminGrant, AdminRecipient
from acnet.domain.custom_domain import CustomDomain, CustomDomainStatus
from acnet.domain.errors import DuplicateRecord
from acnet.domain.forwarding import Forwarding, ForwardingSend, ForwardingStatus
from acnet.domain.institution import Institution, InstitutionStatus
from acnet.domain.mailbox import Mailbox, MailboxKind, MailboxStatus
from acnet.domain.names import local_key
from acnet.domain.outbound import OutboundRequest, OutboundStatus
from acnet.domain.transfer import Transfer, TransferStatus
from acnet.domain.user import User


def _recent(items: Collection[Any], status: Any, limit: int) -> list[Any]:
    found = [i for i in items if status is None or i.status is status]
    return sorted(found, key=lambda i: i.created_at, reverse=True)[:limit]


def _count(items: Collection[Any], status: Any) -> int:
    return sum(1 for i in items if i.status is status)


def _replace_if(items: dict[str, Any], new: Any, status: Any) -> bool:
    current = items.get(new.id)
    if current is None or current.status is not status:
        return False
    items[new.id] = new
    return True


def _page(items: Collection[Any], limit: int, offset: int) -> tuple[list[Any], int]:
    ordered = sorted(items, key=lambda i: i.created_at, reverse=True)
    return ordered[offset : offset + limit], len(ordered)


def _name_matches(user: User, words: Sequence[str]) -> bool:
    text = " ".join(
        part.lower() for n in (user.display_name, user.original_name) if n is not None for part in (n.first, n.last)
    )
    return bool(words) and all(word in text for word in words)


@dataclass(slots=True)
class MemoryUsers:
    items: dict[str, User] = field(default_factory=dict)

    async def get_by_id(self, user_id: str) -> User | None:
        return self.items.get(user_id)

    async def get_many(self, user_ids: Collection[str]) -> Mapping[str, User]:
        return {i: self.items[i] for i in user_ids if i in self.items}

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        return next((u for u in self.items.values() if u.telegram_id == telegram_id), None)

    async def list_by_telegram_ids(self, telegram_ids: Collection[int]) -> Sequence[User]:
        return [u for u in self.items.values() if u.telegram_id in telegram_ids]

    async def list_by_institution(self, institution_id: str) -> Sequence[User]:
        return [u for u in self.items.values() if u.institution_id == institution_id]

    async def count_by_institution(self, institution_ids: Collection[str]) -> Mapping[str, int]:
        return Counter(u.institution_id for u in self.items.values() if u.institution_id in institution_ids)

    async def count(self) -> int:
        return len(self.items)

    async def search(
        self, q: str, *, also_ids: Collection[str] = (), limit: int, offset: int = 0
    ) -> tuple[Sequence[User], int]:
        words = q.lower().split()
        found = [
            u
            for u in self.items.values()
            if not words or str(u.telegram_id) == q.strip() or u.id in also_ids or _name_matches(u, words)
        ]
        return _page(found, limit, offset)

    async def save(self, user: User) -> None:
        if any(u.telegram_id == user.telegram_id and u.id != user.id for u in self.items.values()):
            raise DuplicateRecord("telegram id already registered")
        self.items[user.id] = user


@dataclass(slots=True)
class MemoryInstitutions:
    items: dict[str, Institution] = field(default_factory=dict)

    async def get(self, institution_id: str) -> Institution | None:
        return self.items.get(institution_id)

    async def get_many(self, institution_ids: Collection[str]) -> Mapping[str, Institution]:
        return {i: self.items[i] for i in institution_ids if i in self.items}

    async def find_by_external(self, provider: str, external_id: str) -> Institution | None:
        return next(
            (i for i in self.items.values() if i.provider == provider and i.external_id == external_id), None
        )

    async def find_by_domain(self, domain: str) -> Institution | None:
        return next((i for i in self.items.values() if i.domain == domain), None)

    async def save(self, institution: Institution) -> None:
        self.items[institution.id] = institution

    async def replace_if(self, institution: Institution, *, status: InstitutionStatus) -> bool:
        if institution.domain and any(
            i.domain == institution.domain and i.id != institution.id for i in self.items.values()
        ):
            raise DuplicateRecord("domain already taken")
        return _replace_if(self.items, institution, status)

    async def list_pending(self) -> Sequence[Institution]:
        return [i for i in self.items.values() if i.status is InstitutionStatus.PENDING]

    async def list_recent(self, status: InstitutionStatus | None, limit: int = LIST_LIMIT) -> Sequence[Institution]:
        return _recent(self.items.values(), status, limit)

    async def count(self, status: InstitutionStatus) -> int:
        return _count(self.items.values(), status)


@dataclass(slots=True)
class MemoryMailboxes:
    items: dict[str, Mailbox] = field(default_factory=dict)

    async def get(self, mailbox_id: str) -> Mailbox | None:
        return self.items.get(mailbox_id)

    def _by_key(self, local_part: str, **match: str) -> Mailbox | None:
        key = local_key(local_part)
        found = [
            m
            for m in self.items.values()
            if m.is_open and m.local_key == key and all(getattr(m, name) == value for name, value in match.items())
        ]
        untagged = local_part.split("+", 1)[0].lower()
        return min(found, key=lambda m: (m.local_part != untagged, m.created_at), default=None)

    async def find_open(self, institution_id: str, local_part: str) -> Mailbox | None:
        return self._by_key(local_part, institution_id=institution_id)

    async def find_by_address(self, local_part: str, domain: str) -> Mailbox | None:
        return self._by_key(local_part, domain=domain)

    async def list_by_owner(self, owner_id: str) -> Sequence[Mailbox]:
        return [m for m in self.items.values() if m.owner_id == owner_id]

    async def list_by_owners(self, owner_ids: Collection[str]) -> Sequence[Mailbox]:
        return [m for m in self.items.values() if m.owner_id in owner_ids]

    async def list_by_institution(self, institution_id: str, status: MailboxStatus) -> Sequence[Mailbox]:
        return [m for m in self.items.values() if m.institution_id == institution_id and m.status is status]

    async def list_pending(self) -> Sequence[Mailbox]:
        return [m for m in self.items.values() if m.status is MailboxStatus.PENDING_ADMIN]

    async def count_custom_by_owner(self, owner_id: str) -> int:
        return sum(1 for m in self.items.values() if m.owner_id == owner_id and m.kind is MailboxKind.CUSTOM and m.is_open)

    async def owns_active(self, owner_id: str) -> bool:
        return any(m.owner_id == owner_id and m.is_active for m in self.items.values())

    async def count(self, status: MailboxStatus) -> int:
        return _count(self.items.values(), status)

    async def search(
        self,
        q: str,
        *,
        status: MailboxStatus | None = None,
        owner_ids: Collection[str] = (),
        limit: int,
        offset: int = 0,
    ) -> tuple[Sequence[Mailbox], int]:
        needle = q.strip().lower()
        found = [
            m
            for m in self.items.values()
            if (status is None or m.status is status)
            and (not needle or needle in (m.address or m.local_part) or m.owner_id in owner_ids)
        ]
        return _page(found, limit, offset)

    async def owners_matching(self, q: str, limit: int = LIST_LIMIT) -> Collection[str]:
        needle = q.strip().lower()
        return list({m.owner_id for m in self.items.values() if m.is_open and needle in (m.address or m.local_part)})[:limit]

    async def save(self, mailbox: Mailbox) -> None:
        if mailbox.is_open:
            holder = self._by_key(mailbox.local_part, institution_id=mailbox.institution_id)
            if holder is not None and holder.id != mailbox.id:
                raise DuplicateRecord("address already taken")
        self.items[mailbox.id] = mailbox

    async def replace_if(self, mailbox: Mailbox, *, status: MailboxStatus) -> bool:
        current = self.items.get(mailbox.id)
        if current is not None and current.owner_id != mailbox.owner_id:
            return False
        return _replace_if(self.items, mailbox, status)

    async def change_owner(self, mailbox_id: str, *, from_owner: str, to_owner: str) -> bool:
        current = self.items.get(mailbox_id)
        if current is None or not current.is_open or current.owner_id != from_owner:
            return False
        self.items[mailbox_id] = replace(current, owner_id=to_owner)
        return True

    async def delete(self, mailbox_id: str) -> None:
        self.items.pop(mailbox_id, None)


@dataclass(slots=True)
class MemoryTransfers:
    items: dict[str, Transfer] = field(default_factory=dict)

    async def get(self, transfer_id: str) -> Transfer | None:
        return self.items.get(transfer_id)

    async def list_for_user(self, user_id: str) -> Sequence[Transfer]:
        return [t for t in self.items.values() if user_id in (t.from_user_id, t.to_user_id)]

    async def list_open_by_mailbox(self, mailbox_id: str) -> Sequence[Transfer]:
        return [t for t in self.items.values() if t.mailbox_id == mailbox_id and t.status is TransferStatus.PENDING]

    async def save(self, transfer: Transfer) -> None:
        if transfer.status is TransferStatus.PENDING and any(
            t.to_user_id == transfer.to_user_id and t.id != transfer.id
            for t in await self.list_open_by_mailbox(transfer.mailbox_id)
        ):
            raise DuplicateRecord("transfer already requested")
        self.items[transfer.id] = transfer

    async def replace_if(self, transfer: Transfer, *, previous: Transfer) -> bool:
        current = self.items.get(transfer.id)
        if current is None or (current.status, current.owner_decision, current.admin_decision) != (
            previous.status,
            previous.owner_decision,
            previous.admin_decision,
        ):
            return False
        self.items[transfer.id] = transfer
        return True

    async def list_pending(self) -> Sequence[Transfer]:
        return [t for t in self.items.values() if t.status is TransferStatus.PENDING]

    async def list_recent(self, status: TransferStatus | None, limit: int = LIST_LIMIT) -> Sequence[Transfer]:
        return _recent(self.items.values(), status, limit)

    async def count(self, status: TransferStatus) -> int:
        return _count(self.items.values(), status)


@dataclass(slots=True)
class MemoryOutbound:
    items: dict[str, OutboundRequest] = field(default_factory=dict)

    async def get(self, outbound_id: str) -> OutboundRequest | None:
        return self.items.get(outbound_id)

    async def list_by_owner(self, owner_id: str) -> Sequence[OutboundRequest]:
        return [o for o in self.items.values() if o.owner_id == owner_id]

    async def list_pending_by_mailbox(self, mailbox_id: str) -> Sequence[OutboundRequest]:
        return [o for o in self.items.values() if o.mailbox_id == mailbox_id and o.status is OutboundStatus.PENDING]

    async def save(self, outbound: OutboundRequest) -> None:
        self.items[outbound.id] = outbound

    async def replace_if(self, outbound: OutboundRequest, *, status: OutboundStatus) -> bool:
        return _replace_if(self.items, outbound, status)

    async def list_pending(self) -> Sequence[OutboundRequest]:
        return [o for o in self.items.values() if o.status is OutboundStatus.PENDING]

    async def list_recent(self, status: OutboundStatus | None, limit: int = LIST_LIMIT) -> Sequence[OutboundRequest]:
        return _recent(self.items.values(), status, limit)

    async def count(self, status: OutboundStatus) -> int:
        return _count(self.items.values(), status)


@dataclass(slots=True)
class MemoryCustomDomains:
    items: dict[str, CustomDomain] = field(default_factory=dict)

    async def get(self, domain_id: str) -> CustomDomain | None:
        return self.items.get(domain_id)

    async def find_open_by_domain(self, domain: str) -> CustomDomain | None:
        return next(
            (
                d
                for d in self.items.values()
                if d.domain == domain and d.status is not CustomDomainStatus.REJECTED
            ),
            None,
        )

    async def list_by_owner(self, owner_id: str) -> Sequence[CustomDomain]:
        return [d for d in self.items.values() if d.owner_id == owner_id]

    async def save(self, domain: CustomDomain) -> None:
        self.items[domain.id] = domain

    async def replace_if(self, domain: CustomDomain, *, status: CustomDomainStatus) -> bool:
        return _replace_if(self.items, domain, status)

    async def list_pending(self) -> Sequence[CustomDomain]:
        return [d for d in self.items.values() if d.status is CustomDomainStatus.PENDING_ADMIN]

    async def list_recent(self, status: CustomDomainStatus | None, limit: int = LIST_LIMIT) -> Sequence[CustomDomain]:
        return _recent(self.items.values(), status, limit)

    async def count(self, status: CustomDomainStatus) -> int:
        return _count(self.items.values(), status)


@dataclass(slots=True)
class MemoryForwarding:
    items: dict[str, Forwarding] = field(default_factory=dict)
    sends: list[ForwardingSend] = field(default_factory=list)

    async def get(self, user_id: str) -> Forwarding | None:
        return self.items.get(user_id)

    async def save(self, forwarding: Forwarding) -> None:
        self.items[forwarding.user_id] = forwarding

    async def delete(self, user_id: str) -> None:
        self.items.pop(user_id, None)

    async def take_attempt(self, user_id: str, *, max_attempts: int) -> Forwarding | None:
        current = self.items.get(user_id)
        if current is None or current.is_verified or current.attempts >= max_attempts:
            return None
        self.items[user_id] = replace(current, attempts=current.attempts + 1)
        return self.items[user_id]

    async def confirm(self, user_id: str, *, code_hash: str) -> Forwarding | None:
        current = self.items.get(user_id)
        if current is None or current.is_verified or current.code_hash != code_hash:
            return None
        self.items[user_id] = Forwarding(user_id=user_id, email=current.email, status=ForwardingStatus.VERIFIED)
        return self.items[user_id]

    async def record_send(self, send: ForwardingSend) -> None:
        self.sends.append(send)

    async def sends_since(self, since: datetime, *, user_id: str, target: str) -> Sequence[ForwardingSend]:
        return [s for s in self.sends if s.at > since and (s.user_id == user_id or s.target == target)]


@dataclass(slots=True)
class MemoryAdminRecipients:
    items: dict[int, AdminRecipient] = field(default_factory=dict)

    async def get(self, telegram_id: int) -> AdminRecipient | None:
        return self.items.get(telegram_id)

    async def list_all(self) -> Sequence[AdminRecipient]:
        return sorted(self.items.values(), key=lambda r: r.added_at)

    async def save(self, recipient: AdminRecipient) -> None:
        self.items[recipient.telegram_id] = recipient

    async def delete(self, telegram_id: int) -> bool:
        return self.items.pop(telegram_id, None) is not None


@dataclass(slots=True)
class MemoryAdminGrants:
    items: dict[str, AdminGrant] = field(default_factory=dict)

    async def save(self, grant: AdminGrant) -> None:
        self.items[grant.key] = grant

    async def get(self, key: str) -> AdminGrant | None:
        return self.items.get(key)

    async def take(self, key: str) -> AdminGrant | None:
        return self.items.pop(key, None)


@dataclass(slots=True)
class MemoryStore:
    users: MemoryUsers = field(default_factory=MemoryUsers)
    institutions: MemoryInstitutions = field(default_factory=MemoryInstitutions)
    mailboxes: MemoryMailboxes = field(default_factory=MemoryMailboxes)
    transfers: MemoryTransfers = field(default_factory=MemoryTransfers)
    outbound: MemoryOutbound = field(default_factory=MemoryOutbound)
    custom_domains: MemoryCustomDomains = field(default_factory=MemoryCustomDomains)
    forwarding: MemoryForwarding = field(default_factory=MemoryForwarding)
    admin_recipients: MemoryAdminRecipients = field(default_factory=MemoryAdminRecipients)
    admin_tokens: MemoryAdminGrants = field(default_factory=MemoryAdminGrants)
    admin_sessions: MemoryAdminGrants = field(default_factory=MemoryAdminGrants)
