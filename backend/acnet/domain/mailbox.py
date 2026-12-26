from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

from acnet.domain.errors import AlreadyDecided, InvalidState
from acnet.domain.names import local_key


class MailboxKind(StrEnum):
    PERSONAL = "personal"
    CUSTOM = "custom"


class MailboxStatus(StrEnum):
    PENDING_DOMAIN = "pending_domain"
    PENDING_ADMIN = "pending_admin"
    ACTIVE = "active"
    DENIED = "denied"


@dataclass(frozen=True, slots=True)
class Mailbox:
    id: str
    owner_id: str
    institution_id: str
    local_part: str
    kind: MailboxKind
    status: MailboxStatus
    created_at: datetime
    domain: str | None = None  # None until the institution gets its domain (pending_domain)

    @property
    def local_key(self) -> str:
        return local_key(self.local_part)

    @property
    def address(self) -> str | None:
        return f"{self.local_part}@{self.domain}" if self.domain else None

    @property
    def is_active(self) -> bool:
        return self.status is MailboxStatus.ACTIVE

    @property
    def is_open(self) -> bool:
        """Holds the local part (not denied)."""
        return self.status is not MailboxStatus.DENIED

    def approve_by_admin(self, *, institution_domain: str | None) -> Mailbox:
        """Admin approval. Activates when the institution domain is known, else waits for it."""
        if self.status is not MailboxStatus.PENDING_ADMIN:
            raise AlreadyDecided("mailbox already decided", code="already_decided")
        if institution_domain:
            return replace(self, status=MailboxStatus.ACTIVE, domain=institution_domain)
        return replace(self, status=MailboxStatus.PENDING_DOMAIN)

    def deny(self) -> Mailbox:
        if self.status is not MailboxStatus.PENDING_ADMIN:
            raise AlreadyDecided("mailbox already decided", code="already_decided")
        return replace(self, status=MailboxStatus.DENIED)

    def activate_on_domain(self, domain: str) -> Mailbox:
        """Institution got its domain: pending_domain mailboxes become active."""
        if self.status is not MailboxStatus.PENDING_DOMAIN:
            raise InvalidState("mailbox is not waiting for domain", code="mailbox_not_pending")
        return replace(self, status=MailboxStatus.ACTIVE, domain=domain)
