"""Email address value rules shared by outbound mail and personal forwarding."""

from __future__ import annotations

import re

from acnet.domain.errors import ValidationFailed

MAX_ADDRESS_LEN = 254
_EMAIL_RE = re.compile(
    r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+(\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*"
    r"@([A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+([A-Za-z]{2,63}|[Xx][Nn]--[A-Za-z0-9-]{1,59})"
)
_DOTLESS_PROVIDERS = frozenset({"gmail.com", "googlemail.com"})


def is_email(value: str) -> bool:
    local = value.rpartition("@")[0]
    return len(value) <= MAX_ADDRESS_LEN and len(local) <= 64 and _EMAIL_RE.fullmatch(value) is not None


def parse_email(raw: str, *, code: str = "invalid_email") -> str:
    """One plain `local@domain` address with a lowercase domain. No display names, lists or IP literals."""
    value = raw.strip()
    if not is_email(value):
        raise ValidationFailed("invalid email address", code=code)
    local, _, domain = value.rpartition("@")
    return f"{local}@{domain.lower()}"


def target_key(email: str) -> str:
    """Identifies the real inbox behind an address, so `+tag` and Gmail dot variants share one send limit."""
    local, _, domain = email.lower().rpartition("@")
    local = local.split("+", 1)[0] or local
    if domain in _DOTLESS_PROVIDERS:
        local, domain = local.replace(".", ""), "gmail.com"
    return f"{local}@{domain}"
