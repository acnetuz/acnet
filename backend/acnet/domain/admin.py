from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class AdminRecipient:
    """Extra Telegram user who receives admin notifications and may decide them from Telegram."""

    telegram_id: int
    label: str
    added_at: datetime


@dataclass(frozen=True, slots=True)
class AdminGrant:
    """A login link token or a web session. `key` is the SHA-256 of the secret, never the secret itself."""

    key: str
    telegram_id: int
    expires_at: datetime
