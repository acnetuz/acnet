from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

CODE_TTL = timedelta(minutes=30)
MAX_ATTEMPTS = 5
RESEND_COOLDOWN = timedelta(seconds=60)
SEND_WINDOW = timedelta(hours=24)
MAX_SENDS_PER_USER = 5
MAX_SENDS_PER_TARGET = 3


class ForwardingStatus(StrEnum):
    PENDING = "pending"
    VERIFIED = "verified"


@dataclass(frozen=True, slots=True)
class Forwarding:
    """A user's personal forwarding address. Only an HMAC of the confirmation code is kept."""

    user_id: str
    email: str
    status: ForwardingStatus = ForwardingStatus.PENDING
    code_hash: str | None = None
    expires_at: datetime | None = None
    attempts: int = 0

    @property
    def is_verified(self) -> bool:
        return self.status is ForwardingStatus.VERIFIED


@dataclass(frozen=True, slots=True)
class ForwardingSend:
    """One confirmation code sent. Kept apart from `Forwarding` so limits survive its deletion."""

    id: str
    user_id: str
    target: str
    at: datetime
