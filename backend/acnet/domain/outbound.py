from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

from acnet.domain.errors import AlreadyDecided, InvalidState


class OutboundStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    SENT = "sent"
    DENIED = "denied"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class OutboundFile:
    name: str
    size: int
    file_id: str  # Telegram file_id in the admin chat; bytes are never stored


@dataclass(frozen=True, slots=True)
class OutboundRequest:
    id: str
    owner_id: str
    mailbox_id: str
    mailbox_address: str
    to: str
    subject: str
    body: str
    created_at: datetime
    files: tuple[OutboundFile, ...] = ()
    status: OutboundStatus = OutboundStatus.PENDING
    sender_name: str | None = None  # as reviewed at submission; None on letters older than this field

    def _require_pending(self) -> None:
        if self.status is not OutboundStatus.PENDING:
            raise AlreadyDecided("outbound already decided", code="already_decided")

    def approve(self) -> OutboundRequest:
        self._require_pending()
        return replace(self, status=OutboundStatus.APPROVED)

    def deny(self) -> OutboundRequest:
        self._require_pending()
        return replace(self, status=OutboundStatus.DENIED)

    def withdraw(self) -> OutboundRequest:
        """Approved, but the sender lost the address before the letter left."""
        if self.status is not OutboundStatus.APPROVED:
            raise InvalidState("outbound is not approved", code="outbound_not_approved")
        return replace(self, status=OutboundStatus.DENIED)

    def mark_sent(self) -> OutboundRequest:
        if self.status is not OutboundStatus.APPROVED:
            raise InvalidState("outbound is not approved", code="outbound_not_approved")
        return replace(self, status=OutboundStatus.SENT)

    def mark_failed(self) -> OutboundRequest:
        if self.status is not OutboundStatus.APPROVED:
            raise InvalidState("outbound is not approved", code="outbound_not_approved")
        return replace(self, status=OutboundStatus.FAILED)
