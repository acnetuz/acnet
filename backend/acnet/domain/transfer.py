from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

from acnet.domain.errors import AlreadyDecided, InvalidState


class OwnerDecision(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"


class AdminDecision(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    DENIED = "denied"


class TransferStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    DENIED = "denied"


@dataclass(frozen=True, slots=True)
class Transfer:
    """Rule 5: moves a mailbox when the owner accepts and the admin approves; any denial ends it."""

    id: str
    mailbox_id: str
    address: str
    from_user_id: str
    to_user_id: str
    created_at: datetime
    message: str | None = None
    owner_decision: OwnerDecision = OwnerDecision.PENDING
    admin_decision: AdminDecision = AdminDecision.PENDING
    status: TransferStatus = TransferStatus.PENDING

    def _ensure_open(self) -> None:
        if self.status is not TransferStatus.PENDING:
            raise AlreadyDecided("transfer already decided", code="already_decided")

    def owner_respond(self, accept: bool) -> Transfer:
        self._ensure_open()
        if self.owner_decision is not OwnerDecision.PENDING:
            raise AlreadyDecided("owner already responded", code="already_decided")
        if not accept:
            return replace(self, owner_decision=OwnerDecision.DECLINED, status=TransferStatus.DENIED)
        return replace(self, owner_decision=OwnerDecision.ACCEPTED)

    def admin_decide(self, approve: bool) -> Transfer:
        self._ensure_open()
        if self.admin_decision is not AdminDecision.PENDING:
            raise AlreadyDecided("admin already decided", code="already_decided")
        if not approve:
            return replace(self, admin_decision=AdminDecision.DENIED, status=TransferStatus.DENIED)
        return replace(self, admin_decision=AdminDecision.APPROVED)

    def cancel(self) -> Transfer:
        """The mailbox moved some other way, so an open transfer of it can no longer complete."""
        self._ensure_open()
        return replace(self, status=TransferStatus.DENIED)

    @property
    def ready_to_complete(self) -> bool:
        return (
            self.status is TransferStatus.PENDING
            and self.owner_decision is OwnerDecision.ACCEPTED
            and self.admin_decision is AdminDecision.APPROVED
        )

    def complete(self) -> Transfer:
        if not self.ready_to_complete:
            raise InvalidState("transfer needs owner accept and admin approval", code="transfer_not_ready")
        return replace(self, status=TransferStatus.COMPLETED)
