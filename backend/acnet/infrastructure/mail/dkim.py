"""DKIM: signing outbound messages (relaxed/relaxed, rsa-sha256) and checking inbound senders."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import Any

import dkim

log = logging.getLogger(__name__)

DNS_TIMEOUT = 5
MAX_SIGNATURES = 5

SIGNED_HEADERS = [
    b"from",
    b"to",
    b"reply-to",
    b"subject",
    b"date",
    b"message-id",
    b"mime-version",
    b"content-type",
    b"content-transfer-encoding",
]


def sign_message(raw: bytes, *, domain: str, selector: str, private_key_pem: bytes) -> bytes:
    """Prepend a DKIM-Signature header. `raw` must use CRLF line endings (email.policy.SMTP)."""
    signature = dkim.sign(
        raw,
        selector.encode("ascii"),
        domain.encode("ascii"),
        private_key_pem,
        include_headers=SIGNED_HEADERS,
        canonicalize=(b"relaxed", b"relaxed"),
    )
    return signature + raw


def is_aligned(signer: str, author: str) -> bool:
    """The signing domain is the author's domain or a parent of it (never a bare top-level domain)."""
    return signer == author or ("." in signer and author.endswith("." + signer))


def has_aligned_signature(raw: bytes, sender: str, dnsfunc: Callable[..., Any] | None = None) -> bool:
    """Blocking (DNS and hashing): call it off the event loop."""
    author = sender.rpartition("@")[2].lower()
    if not author:
        return False
    try:
        message = dkim.DKIM(raw, timeout=DNS_TIMEOUT)
        names = [name.lower() for name, _ in message.headers]
        if names.count(b"from") != 1:
            return False  # which author was signed would be ambiguous
        for index in range(min(names.count(b"dkim-signature"), MAX_SIGNATURES)):
            if _signature_holds(raw, index, author, dnsfunc):
                return True
    except dkim.DKIMException:
        pass
    return False


def _signature_holds(raw: bytes, index: int, author: str, dnsfunc: Callable[..., Any] | None) -> bool:
    verifier = dkim.DKIM(raw, timeout=DNS_TIMEOUT)
    try:
        prepared = verifier.verify_headerprep(index)
        if not prepared:
            return False
        fields = prepared[0]
        # `l=` signs only a prefix of the body, so anything could follow it.
        if b"l" in fields or not is_aligned(fields[b"d"].decode("ascii", "replace").strip().lower(), author):
            return False
        return bool(verifier.verify(index, **({"dnsfunc": dnsfunc} if dnsfunc else {})))
    except Exception as exc:  # hostile signatures and DNS answers raise far more than DKIMException
        log.info("dkim check failed: %s", type(exc).__name__)
        return False


class DkimSenderAuthenticator:
    """Implements application.ports.SenderAuthenticator."""

    async def __call__(self, raw: bytes, sender: str) -> bool:
        return await asyncio.to_thread(has_aligned_signature, raw, sender)
